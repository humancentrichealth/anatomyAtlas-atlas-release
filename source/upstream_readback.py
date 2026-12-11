# Copyright (c) 2026 Timothy Charles Holborn
# CC BY-NC-ND 4.0 https://creativecommons.org/licenses/by-nc-nd/4.0/
"""Authenticate all exact X03 upstream outer digest commitments from actual files."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json,sys,time
import author as a
sys.path[:0]=[str(a.DISPATCH),str(a.REPO/'master/production/medical-atlas')]
from release_shapes import DIGEST_PREDICATES
from stage_wave84 import filesystem_path,sha256

def read(path):
    return json.loads(path.read_bytes())

def verify():
    dag=a.DISPATCH/'ATLAS-RELEASE-dag-input.json'
    deadline=time.monotonic()+3600
    while not dag.is_file():
        if time.monotonic()>deadline: raise TimeoutError(dag)
        time.sleep(5)
    expected=read(dag)
    rows=read(a.DISPATCH/'nonindex-outer-seal.json')['jobs']
    assert len(rows)==101
    for dep in expected['sealedIndexDependencies']:
        rows[dep]=read(a.DISPATCH/'reviews'/(dep+'-approved.json'))
    assert len(rows)==104 and len({r['assetId'] for r in rows.values()})==104
    index={tuple(row) for row in expected['indexStatements']}
    def inspect(item):
        job,row=item
        observed={}
        for role,entry in row['files'].items():
            path=filesystem_path(a.REPO/entry['path'])
            digest=sha256(path)
            assert digest==entry['sha256'] and (row['assetId'],a.NS+DIGEST_PREDICATES[role],'urn:sha256:'+digest) in index,(job,role)
            observed[role]={'path':str(path),'sha256':digest}
        return job,{'assetId':row['assetId'],'digests':observed}
    with ThreadPoolExecutor(max_workers=4) as pool:
        matches=dict(pool.map(inspect,rows.items()))
    a.save(a.HERE/'physical-upstream-dag-readback.json',{'dag':a.pin(dag),'actualOuterFileSets':104,
        'actualOuterFiles':520,'jobs':matches,'scope':'All native master index outer digests matched their exact physical releases.'})

if __name__=='__main__':verify()
