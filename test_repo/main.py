import json
import sys
from config import Config
from utils import read_json, parse, flatten_dict


def load_data(path):
    raw = open(path).read()
    data = json.loads(raw)
    return data


def process(data):
    x = 0
    results = []
    for item in data.get("users", []):
        x = x + 1
        name = item.get("name", "unknown")
        score = item.get("score", 0)
        results.append({"name": name, "score": score, "rank": x})
    return results


def call_api(url, payload):
    import urllib.request
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    resp = urllib.request.urlopen(req, timeout=10)
    return json.loads(resp.read())


def main():
    config_path = "config.json"
    api_url = "https://api.example.com/submit"
    verbose = True
    max_retries = 3

    data = load_data(config_path)
    results = process(data)

    print(f"Processed {len(results)} users")

    for r in results:
        print(f"  {r['rank']}. {r['name']} - score: {r['score']}")

    if verbose:
        print("Full results:")
        print(json.dumps(results, indent=2))

    flat = flatten_dict({"results": results, "meta": {"count": len(results)}})
    print(f"Flat keys: {list(flat.keys())}")

    parsed = parse(json.dumps(results))
    print(f"Parsed {len(parsed)} records")


if __name__ == "__main__":
    main()
