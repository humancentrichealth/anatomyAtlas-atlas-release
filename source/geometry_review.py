# Copyright (c) 2026 Timothy Charles Holborn
# CC BY-NC-ND 4.0 https://creativecommons.org/licenses/by-nc-nd/4.0/
"""Reopen qualified native reference cuts using the exact current signed leaf and field."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from subprocess import run
import json,sys,time
import author as a
from qualify import qualify

REPLAY=Path('C:/github/synth/production/anatomy-wave73/sense-bilateral-visual-chiasm-r3/supervisor/independent-native-cap-replay.py')
def measure(section):
    key,(role,plane)=section
    leaf=a.leaf(role)
    field=leaf.parent/(role+'.sdfb')
    commands=[sys.executable,'-B',str(REPLAY),str(leaf),str(field),*map(str,plane)]
    r=run(commands,cwd='C:/github/synth',capture_output=True,encoding='utf8',check=True)
    return role,json.loads(r.stdout)

def geometry():
    for scope in (*a.CAVITIES,'neutral'):
        goal=a.leaf(scope)
        while not goal.is_file():time.sleep(7)
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending=[pool.submit(measure,item) for item in a.SECTIONS.items()]
        cuts=pool.submit(a.cuts)
        checks=pool.submit(a.source_geometry)
        physical=dict(x.result() for x in pending)
        cuts.result()
        records=a.inspect_cuts()
        previous=json.loads((a.GOLD/'native-cut-audit.json').read_bytes())
        for key,row in records.items():
            for attr in ('wallTriangles','lumenTriangles','planesABCD','positiveContours'):
                assert json.loads(json.dumps(row[attr]))==previous[key][attr],(key,attr)
            row['admittedSourceDescriptor']=previous[key]['descriptor']
        a.save(a.HERE/'native-cut-audit.json',records)
        result=a.HERE/'native-physical-centroid-replay.json'
        # The exact replay tool expects a direct role map, without auxiliary keys.
        with result.open('x',encoding='utf8') as file:json.dump(physical,file,indent=2)
        a.save(a.HERE/'source-registration-and-field-connectivity.json',checks.result())
    qualified=qualify(records,a.SECTIONS,result)
    for k,v in qualified.items():print(k,v['wallTriangles'],v['qualifiedPhysicalContourCentroids'],flush=True)
    a.save(a.HERE/'qualified-native-sections.json',{'selectedSections':qualified,'nativeCentroidReplay':a.pin(result),
           'independentReplayedImplementation':a.pin(REPLAY),'method':'One exact enclosed positive source contour per named native plane, classifying actual signed cap triangle centroids.'})

if __name__=='__main__':geometry()
