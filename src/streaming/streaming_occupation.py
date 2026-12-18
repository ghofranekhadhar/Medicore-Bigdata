"""Spark streaming des événements d'occupation simulés et séparés."""
from __future__ import annotations
import argparse,csv,json,math,os
from datetime import datetime,timezone
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError
import redis
from pyspark.sql import SparkSession,functions as F
from pyspark.sql.types import *
SCHEMA=StructType([StructField(x,StringType(),True) for x in ['event_id','run_id','event_time','delegation','type_evenement','urgence','source','schema_version','centre_id']]+[StructField('delegation_code',IntegerType(),True)])
ROOT=Path(os.environ.get('ACCESSFLOW_ROOT','/home/jovyan/work'))
PARAM=json.loads((ROOT/'config/orientation_parametres.json').read_text(encoding='utf-8'))
VALID_CODES=set(range(1551,1567))
def reference():
 rows={}
 with (ROOT/'results/geographie/indicateurs_delegations.csv').open(encoding='utf-8-sig') as f:
  for r in csv.DictReader(f): rows[int(r['Code delegation population'])]={'delegation':r['Delegation'],'centres':int(r['Nombre de centres'])}
 if len(rows)!=16: raise ValueError('Référentiel attendu : 16 délégations')
 return rows
def centres_reference():
 """centre_id -> délégation, depuis le référentiel validé des 93 centres."""
 out={}
 with (ROOT/'results/geographie/centres_reference.csv').open(encoding='utf-8-sig') as f:
  for r in csv.DictReader(f): out[r['centre_id']]=int(r['delegation_code'])
 return out
def ensure_index(url,index):
 body={'settings':{'number_of_replicas':0},'mappings':{'properties':{'snapshot_time':{'type':'date'},'delegation_code':{'type':'integer'},'delegation':{'type':'keyword'},'presents':{'type':'integer'},'capacite':{'type':'integer'},'occupation_pourcent':{'type':'float'},'statut':{'type':'keyword'},'attente_estimee_min':{'type':'integer'},'source':{'type':'keyword'}}}}
 req=Request(f'{url}/{index}',data=json.dumps(body).encode(),method='PUT',headers={'Content-Type':'application/json'})
 try:urlopen(req,timeout=10).read()
 except HTTPError as exc:
  detail=exc.read().decode('utf-8','replace')
  if 'resource_already_exists_exception' not in detail: raise RuntimeError(f'Elasticsearch {exc.code}: {detail}') from exc
def snapshots(rd,ref,timestamp):
 values=rd.hgetall('accessflow:occupation:presents');out=[]
 for code,row in sorted(ref.items()):
  present=max(0,int(values.get(str(code),0)));cap=row['centres']*PARAM['places_par_centre'];rate=None if cap==0 else round(100*present/cap,2);status='sans_capacite' if cap==0 else ('sature' if rate>90 else 'charge' if rate>=70 else 'normal');wait=None if cap==0 else math.ceil(present/max(cap,1))*PARAM['duree_moyenne_consultation_min']
  out.append({'snapshot_time':timestamp,'delegation_code':code,'delegation':row['delegation'],'nombre_centres_reel':row['centres'],'presents':present,'capacite':cap,'occupation_pourcent':rate,'statut':status,'attente_estimee_min':wait,'source':'simulation'})
 return out
def index_snapshots(url,index,rows):
 lines=[]
 for row in rows: lines.extend((json.dumps({'index':{'_index':index,'_id':f"{row['snapshot_time']}:{row['delegation_code']}"}}),json.dumps(row)))
 req=Request(f'{url}/_bulk',data=('\n'.join(lines)+'\n').encode(),method='POST',headers={'Content-Type':'application/x-ndjson'})
 reply=json.loads(urlopen(req,timeout=15).read())
 if reply.get('errors'): raise RuntimeError(f"Erreur d'indexation : {reply}")
def main():
 p=argparse.ArgumentParser();p.add_argument('--bootstrap',default='kafka:9092');p.add_argument('--topic',default='accessflow.occupation.v1');p.add_argument('--checkpoint',default='/home/jovyan/work/results/orientation/checkpoints/occupation');p.add_argument('--mongo-uri',default='mongodb://mongodb:27017');p.add_argument('--redis-host',default='redis');p.add_argument('--es-url',default='http://elasticsearch:9200');p.add_argument('--index',default='accessflow-occupation-simulation-v1');p.add_argument('--max-seconds',type=int,default=0);a=p.parse_args()
 ref=reference();centres=centres_reference();ensure_index(a.es_url,a.index);spark=SparkSession.builder.appName('accessflow-occupation').getOrCreate();spark.sparkContext.setLogLevel('WARN')
 mongo=MongoClient(a.mongo_uri);col=mongo.accessflow.occupation_simulation;col.create_index('event_id',unique=True);rd=redis.Redis(host=a.redis_host,decode_responses=True)
 raw=spark.readStream.format('kafka').option('kafka.bootstrap.servers',a.bootstrap).option('subscribe',a.topic).option('startingOffsets','latest').load().select(F.from_json(F.col('value').cast('string'),SCHEMA).alias('e')).select('e.*')
 valid=F.col('event_id').isNotNull()&F.col('run_id').isNotNull()&F.col('delegation_code').isin(*VALID_CODES)&F.col('delegation').isNotNull()&F.col('centre_id').isin(*centres)&F.col('type_evenement').isin('arrivee','depart')&F.col('urgence').isin('normale','urgente')&(F.col('source')=='simulation')&(F.col('schema_version')=='1.0')
 def batch(df,bid):
  bad=df.filter(~valid).count()
  if bad: rd.incrby('accessflow:occupation:rejets',bad)
  inserted=0
  for r in df.filter(valid).collect():
   d=r.asDict()
   if centres[d['centre_id']] != d['delegation_code']:
    rd.incr('accessflow:occupation:rejets');continue
   try: col.insert_one({**d,'ingested_at':datetime.now(timezone.utc).isoformat()})
   except DuplicateKeyError: continue
   delta=1 if d['type_evenement']=='arrivee' else -1; key=str(d['delegation_code']);rd.eval("local v=redis.call('HINCRBY',KEYS[1],ARGV[1],ARGV[2]); if v<0 then redis.call('HSET',KEYS[1],ARGV[1],0) end; return v",1,'accessflow:occupation:presents',key,delta);rd.eval("local v=redis.call('HINCRBY',KEYS[1],ARGV[1],ARGV[2]); if v<0 then redis.call('HSET',KEYS[1],ARGV[1],0) end; return v",1,'accessflow:occupation:centres',d['centre_id'],delta);inserted+=1
  if inserted:index_snapshots(a.es_url,a.index,snapshots(rd,ref,datetime.now(timezone.utc).isoformat()))
  print(json.dumps({'batch_id':bid,'inserted':inserted,'rejected':bad}))
 q=raw.writeStream.foreachBatch(batch).option('checkpointLocation',a.checkpoint).start()
 if a.max_seconds:q.awaitTermination(a.max_seconds);q.stop()
 else:q.awaitTermination()
if __name__=='__main__': main()
