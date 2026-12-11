# Copyright (c) 2026 Timothy Charles Holborn
# CC BY-NC-ND 4.0 https://creativecommons.org/licenses/by-nc-nd/4.0/
"""Deterministically seal the native release-geometry components before DAG graph commitments."""
from concurrent.futures import ThreadPoolExecutor
import sys,json,time
import author as a

def precommit():
    # New semantic IDs and field handles are built from the same reviewed profiles.
    leaf=a.leaf('cranial').parent/(a.SLUG+'.10d')
    until=time.monotonic()+2400
    while not leaf.is_file() and time.monotonic()<until:
        time.sleep(8)
    if not leaf.is_file():raise FileNotFoundError(leaf)
    sys.path.insert(0,str(a.DISPATCH))
    sys.path.insert(0,str(a.REPO/'master/production/medical-atlas'))
    from release_indexes import native_components
    components,_=native_components(leaf)
    receipt=a.HERE/'native-component-precommit.json'
    if receipt.exists():
        other=json.loads(receipt.read_bytes())
        if other['components']!=components:
            # Keep any earlier unadmitted neutral proof at its own candidate name.
            receipt.rename(a.HERE/'superseded-neutral-component-precommit.json')
        else:return
    a.save(receipt,{'assetId':a.ASSET,'leaf':a.pin(leaf),'components':components})
    print(a.ASSET,a.pin(leaf)['sha256'],components,flush=True)

if __name__=='__main__':
    if sys.argv[1]=='precommit':precommit()
    else:
        with ThreadPoolExecutor(max_workers=3) as pool:list(pool.map(a.seal,a.CAVITIES))
