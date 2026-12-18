# Remet à zéro l'occupation simulée dans Redis (à lancer depuis la racine BigData_sante)
docker compose -f .\elk\docker-compose.yml exec redis redis-cli DEL accessflow:occupation:presents accessflow:occupation:centres
