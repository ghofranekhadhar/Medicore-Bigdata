# -*- coding: utf-8 -*-
import json
import urllib.request


def get(url):
    req = urllib.request.Request(url, headers={"kbn-xsrf": "true"})
    with urllib.request.urlopen(req, timeout=40) as response:
        return json.load(response)


found = get(
    "http://127.0.0.1:5602/api/saved_objects/_find?type=visualization&per_page=100&search=accessflow*"
)
print("total", found.get("total"))
for obj in found.get("saved_objects", []):
    title = obj["attributes"].get("title")
    print(obj["id"], "|", title)

print("--- search orientation ---")
found = get(
    "http://127.0.0.1:5602/api/saved_objects/_find?type=visualization&per_page=100&search_fields=title&search=Orientation"
)
for obj in found.get("saved_objects", []):
    print(obj["id"], "|", obj["attributes"].get("title"))
