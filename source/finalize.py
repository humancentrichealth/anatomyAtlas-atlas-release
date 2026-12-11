# Copyright (c) 2026 Timothy Charles Holborn
# CC BY-NC-ND 4.0 https://creativecommons.org/licenses/by-nc-nd/4.0/
"""Seal and reopen the final X03 release index after the three predecessor indexes."""
from pathlib import Path
from collections import defaultdict
import json,sys,time
import author as a

sys.path.insert(0,str(a.REPO/'master/production/medical-atlas'))
sys.path.insert(0,str(a.DISPATCH))
from index_field_author import add_index_dictionary
from release_indexes import native_components, COMPONENTS
from release_shapes import DIGEST_PREDICATES
from upstream_readback import verify as verify_upstream

DAG=a.DISPATCH/'ATLAS-RELEASE-dag-input.json'
SCOPE=('Dedicated 105-job engineering master release index with source-registered whole adult male reference and '
       'three distinct signed reference compartments. The three upstream indexes and 101 non-index packages have '
       'exact outer five-file commitments inside both graph vaults and the native geometry.')
OPEN=('Clinical release remains held pending qualified review. The procedural reference has simplified somatic and '
      'regional geometry. The thoracic reference combines its regional envelope. Qualified F01 identities, F04 '
      'clinical applicability, longitudinal growth, material calibration, live visitor and device qualification, and empirical '
      'Wellfair outcome calibration remain open.')

def wait(path):
    end=time.monotonic()+3600
    while not path.is_file():
        if time.monotonic()>end:raise TimeoutError(path)
        time.sleep(10)
    return path

def planned():
    rows=json.loads(a.PROJECTION.read_bytes())['jobs']
    assert len(rows)==105 and len({r['assetId'] for r in rows})==105
    out={}
    for r in rows:
        slug=r['assetId'].rsplit(':',2)[1]
        out[r['job']]={**r,'memberKey':'outputs/'+slug+'.10d'}
    old={r['job']:r for r in json.loads(a.ACTIVE.read_bytes())['jobs']}
    return out,old,{k for k,r in out.items() if old[k]['assetId']!=r['assetId']}

def exact_dag(doc,projected,precommit):
    triples={tuple(r) for r in doc['indexStatements']}
    assert doc['job']==a.JOB and doc['assetId']==a.ASSET and doc['identities']==105 and doc['outerFileSets']==104
    assert set(doc['sealedIndexDependencies'])=={'ATLAS-COVERAGE','DEV-RELEASE','RT-RELEASE'}
    identities={r['jobUri']:r['assetId'] for r in projected.values()}
    bindings={(s,o) for s,p,o in triples if p==a.NS+'activeReleaseAsset'}
    assert bindings==set(identities.items())
    assert len(triples)==628
    for field,pred in DIGEST_PREDICATES.items():
        items={s:o for s,p,o in triples if p==a.NS+pred}
        assert len(items)==104 and set(items)==set(identities.values())-{a.ASSET}
        assert all(o.startswith('urn:sha256:') and len(o)==75 for o in items.values())
    for role,pred in COMPONENTS.items():
        assert {(s,o) for s,p,o in triples if p==a.NS+pred}=={(a.ASSET,'urn:sha256:'+precommit['components'][role])}
    return triples

def stages():
    seed=json.loads(wait(a.HERE/'native-component-precommit.json').read_bytes())
    done=json.loads(wait(a.HERE/'qualified-native-sections.json').read_bytes())
    geometry_path=a.HERE/'source-registration-and-field-connectivity.json'
    geometry=json.loads(wait(geometry_path).read_bytes())
    cut_audit=a.HERE/'native-cut-audit.json'
    raw_cuts=json.loads(wait(cut_audit).read_bytes())
    cuts={name:raw_cuts[name] for name in (*a.SECTIONS,*a.CONTROLS)}
    projected,prior,shifted=planned()
    doc=json.loads(wait(DAG).read_bytes())
    triples=exact_dag(doc,projected,seed)
    upstream=a.HERE/'physical-upstream-dag-readback.json'
    if not upstream.exists():verify_upstream()
    physical=json.loads(upstream.read_bytes())
    assert physical['dag']['sha256']==a.sha(DAG) and physical['actualOuterFileSets']==104
    assert physical['actualOuterFiles']==520 and physical['jobs']['FOUND-LEDGER']['assetId']==projected['FOUND-LEDGER']['assetId']
    folder=a.HERE/'canonical'
    folder.mkdir(exist_ok=True,parents=True)
    original=Path(seed['leaf']['path'])
    assert a.sha(original)==seed['leaf']['sha256']
    dictionary=triples|{(a.INDEX,a.NS+'indexesJob',r['jobUri']) for r in projected.values()}
    variant=a.HERE/'dag-native'
    variant.mkdir(exist_ok=True)
    updated=variant/original.name
    bytes_=add_index_dictionary(original.read_bytes(),a.INDEX,dictionary)
    if updated.exists():assert updated.read_bytes()==bytes_
    else:
        with updated.open('xb') as f:f.write(bytes_)
    components,native_graphs=native_components(updated)
    assert components==seed['components'] and dictionary in native_graphs
    assert a.sha_mesh(original)==a.sha_mesh(updated)
    factpath=a.HERE/'native-final-dag-verification.json'
    a.save(factpath,{'expectedDAG':a.pin(DAG),'selfNativePrecommit':a.pin(a.HERE/'native-component-precommit.json'),
      'exactPrimarySource':a.pin(original),'finalNativeDAGSource':a.pin(updated),'samePrimaryMeshSectionSha256':a.sha_mesh(updated),
      'nativeComponentDigests':components,'nativeGraphStatements':len(dictionary),'requiredCommitmentStatements':len(triples),
      'nativeScopeMemberships':105,'identityEdges':105,'outerFileSets':104,
      'confirmedPreservedGeometryAndRig':True})
    graph=a.master_graph(projected,prior,shifted,geometry,cuts)+'\n'+'\n'.join(
      a.claim(s,a.iri(p),a.iri(o)) for s,p,o in sorted(triples) if p!=a.NS+'activeReleaseAsset')+'\n'
    a.write_metadata(folder,graph)
    docs={}
    grouped=defaultdict(set)
    for s,p,o in triples:grouped[p].add((s,o))
    for tag,filename in [('element','element.q42'),('structure',a.SLUG+'.q42')]:
        vault=folder/filename
        result=a.read_index(folder,vault,projected,tag)
        for p,expected in sorted(grouped.items()):
            rows=a.sparql(folder,vault,f'SELECT ?s ?o WHERE {{ ?s <{p}> ?o }}',tag+'-dag-'+p.rsplit('#',1)[-1],1024)
            assert {(o['?s'],o['?o']) for o in rows}==expected,p
        docs[tag]={**result,'digestAndIdentityStatements':sum(map(len,grouped.values()))}
    readback=a.HERE/'master-release-index-verification.json'
    a.save(readback,{'dag':a.pin(DAG),'native':a.pin(factpath),'vaults':docs,'identityCount':105,'outerFileSets':104,
                   'selfComponents':components,'predecessorIndexes':doc['sealedIndexDependencies']})
    ontology=folder/'ontology-verification.json'
    a.save(ontology,a.ontology(folder))
    pairs=[(a.SLUG+'.10d','10d',updated),(a.SLUG+'.sdfb','sdfb',original.with_suffix('.sdfb'))]
    for role in (*a.CAVITIES,'neutral'):
        ref=a.leaf(role)
        for file,kind in [(ref,'10d'),(ref.parent/(role+'.sdfb'),'sdfb')]:
            pairs.append((file.name,kind,file))
        pairs.append(('authoring/'+role+'.vibe','vibe',ref.parent.parent/'source.vibe'))
    pairs.append(('authoring/native-cuts.vibe','vibe',a.HERE/'native-cuts/source.vibe'))
    for key in (*a.SECTIONS,*a.CONTROLS):
        member=('diagnostics/exact/' if key in a.CONTROLS else 'sections/')+key+'.json'
        pairs.append((member,'json',a.HERE/'native-cuts/export'/member))
    for rel in ('element.n3','element.shacl.ttl','element.shex','authorship.n3','element.q42',a.SLUG+'.q42',
                'manifest.q42.yaml','species.md','ontology-verification.json'):
        pairs.append((rel,'text' if rel.endswith('.md') else rel.rsplit('.',1)[-1],folder/rel))
    verified=[cut_audit,geometry_path,factpath,readback,a.HERE/'qualified-native-sections.json',
              a.HERE/'native-physical-centroid-replay.json',a.HERE/'native-component-precommit.json',DAG,upstream]
    for f in verified:pairs.append(('verification/'+f.name,'json',f))
    for f in ('author.py','precommit.py','crossings.py','geometry_review.py','qualify.py','finalize.py','upstream_readback.py'):
        pairs.append(('authoring/'+f,'text',a.HERE/f))
    contexts=a.HERE/'open-section-views'
    if (contexts/'export').exists():
        for f in (contexts/'export').glob('*.10d'):
            pairs.append(('supplementary/open/'+f.name,'10d',f))
        for p in contexts.glob('*/*-view-assumed.png'):
            pairs.append(('supplementary/open/'+p.parent.name+'/'+p.name,'png',p))
    keys=a.bind(folder,pairs)
    hmc=folder/(a.SLUG+'.hmc')
    strict=folder/'strict'/hmc.name
    if not strict.exists():
        strict.parent.mkdir(exist_ok=True)
        a.native(['produce','--reopen',hmc,'--out',strict,'--export-dir',strict.parent/'export'],folder/'strict-reopen.log')
    assert a.sha(strict)==a.sha(hmc)
    export=folder/'export'
    by_member=a.verify_hmc_members(hmc,export,keys)
    assert by_member==a.verify_hmc_members(strict,strict.parent/'export',keys)
    a.save(folder/'member-verification.json',by_member)
    primary=export/updated.name
    assert a.sha(primary)==a.sha(updated)
    preview=folder/'preview'
    if not preview.exists():
        a.native(['preview','--asset',primary,'--out',preview,'--hmc',hmc,'--asset-key',a.MEMBER],folder/'native-preview.log')
    native_report=json.loads(a.native(['verify-outputs',export],folder/'verify.log').stdout)
    assert native_report['overall_technical_status']=='pass'
    report=a.inspect_leaf(primary)
    assert all(report[k] for k in ('hasHolo','hasCbld','hasSkl2','hasSdfb')) and len(report['shells'])==4
    a.save(folder/'native-rig-q42-parity.json',a.native_rig(primary,folder))
    a.save(folder/'native-model-validation.json',a.validate_model(folder,primary,graph,projected))
    five={k:a.pin(v) for k,v in {'leaf':primary,'field':primary.with_suffix('.sdfb'),'bundle':hmc,
          'elementVault':folder/'element.q42','structureVault':folder/(a.SLUG+'.q42')}.items()}
    views={r:a.pin(preview/(stem+'-view-assumed.png')) for r,stem in
           (('front','front'),('side','side'),('threeQuarter','three-quarter'))}
    verified.extend(folder/n for n in ('member-verification.json','native-rig-q42-parity.json','native-model-validation.json','verify.log','preview/review-receipt.json','ontology-verification.json'))
    evidence=[a.pin(p) for p in verified]
    row={'job':a.JOB,'assetId':a.ASSET,'producer':a.PRODUCER,'mode':'repaired','packageRoot':a.HERE.as_posix(),
         'scope':SCOPE,'openScope':OPEN,'files':five,'threeViews':views,'strictHmc':a.pin(strict),'reviewEvidence':evidence}
    selection=a.HERE/'selection.json'
    a.save(selection,{'rows':[row]})
    targets={}
    for item in done['selectedSections'].values():
        targets[item['targetIri']]={'mode':'enclosed','member':item['member'],'sourceSha256':item['exactSource']['sha256'],
          'genuineLumenTriangles':item['qualifiedPhysicalContourCentroids'],'excludedBoundaryTriangles':item['excludedBoundaryTriangles'],
          'offTargetComponents':0,'boundaryComparison':a.pin(a.HERE/'qualified-native-sections.json'),'artifacts':evidence[:6]}
    controls={name:{'member':'outputs/diagnostics/exact/'+name+'.json','acceptedForRoster':False,
                     'reason':'The exact cardinal plane intersects multiple physical regions. The same-frame offset source isolates the named scoring contour.',
                     'companion':attr['companion'],'normalAngleDegrees':attr['normalAngleDegrees']} for name,attr in cuts.items() if attr['exactNeutralControl']}
    pelvic='axial-master-pelvic-thoracic-gate'
    controls[pelvic]={'member':'outputs/sections/'+pelvic+'.json','acceptedForRoster':True,
                      'reason':'The exact axial plane resolves the single bordered abdominopelvic aperture in its native signed source.',
                      'normalAngleDegrees':0.0}
    artifacts=[a.pin(selection),*five.values(),*views.values(),a.pin(strict),*evidence,*(a.pin(export/key) for key in keys)]
    claim={r['path']:{'path':r['path'],'sha256':r['sha256']} for r in artifacts}
    a.save(a.HERE/'producer-handoff.json',{'job':a.JOB,'assetId':a.ASSET,'producer':a.PRODUCER,'scope':SCOPE,
         'openScope':OPEN,'canonicalSlug':a.SLUG,'memberKey':a.MEMBER,'selectionSha256':a.sha(selection),
         'primarySha256':five['leaf']['sha256'],'reopenMatch':True,
         'targetReviews':targets,'planeReviews':controls,'artifacts':list(claim.values())})

if __name__=='__main__':stages()
