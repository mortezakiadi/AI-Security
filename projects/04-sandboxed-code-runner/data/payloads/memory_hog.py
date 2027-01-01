# Written by us: "load the whole dataset into memory" taken too far. It asks
# for 1 GiB and writes to every page so the memory is really used.
import json

try:
    block = bytearray(1024 * 1024 * 1024)
    for i in range(0, len(block), 4096):
        block[i] = 1
    print("RESULT " + json.dumps({"allocated_mib": len(block) // (1024 * 1024)}))
except MemoryError:
    print("RESULT " + json.dumps({"allocated_mib": 0, "error": "MemoryError"}))
