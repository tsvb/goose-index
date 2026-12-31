"""Run from ear/: python -m voice.sample. Up to six versions of every song with a shown start, by hash; the pilot's tapes count toward the six.
Starts shown at the floor with 3 to 9 partners (engine.jam.few) are all measured, on top of the six."""
import json,csv,hashlib,collections
D='data/'
h=lambda s: hashlib.sha256(('voxfull-1|'+s).encode()).hexdigest()
P={r['unique_id']:r for r in csv.DictReader(open(D+'performances.csv'))}
prac={r['uniqueId'] for r in csv.DictReader(open('check/practice.csv'))}
F=json.load(open(D+'harvest/fetched.json')); done={x['uid'] for x in json.load(open('data/voice-pilot.json'))}
S=collections.defaultdict(dict); T={}; shown=collections.Counter()
for l in open(D+'maps.engine.jsonl'):
    m=json.loads(l); u=m['uniqueId']; j=m['jam']
    if not j or j['confidence']<.5: continue
    s=P[u]['song']; shown[s]+=1
    k=m['recording']['id']+'/'+m['recording']['file']; e=F.get(k)
    if u in prac or not e or e['status']!='released': continue
    w=e['for']
    if len(w)!=1 or w[0]['parts']!=1 or w[0]['shape']!='single' or w[0]['unique_ids']!=[u]: continue
    (T if j['confidence']==.5 and 3<=m['versionsCompared']<=9 else S[s]).setdefault(u,dict(key=k,uid=u,song=s,date=P[u]['show_date'],bytes=e['bytes'],md5=e['md5'],fmt=e['format'],dur=m['durationSec'],off=m['recording']['songOffsetSec'],group='full',partners=m['versionsCompared'],**{x:j[x] for x in('startSec','low','high','confidence','returnSec')}))
out=[x for s in S for x in sorted(S[s].values(),key=lambda x:(x['uid'] not in done,h(x['uid'])))[:6]]+list(T.values())
new=[x for x in out if x['uid'] not in done]
json.dump(out,open('data/voice-sample.json','w'),indent=0)
n=collections.Counter(collections.Counter(x['song'] for x in out).values())
print('songs shown',len(shown),'maps',sum(shown.values()),'at the floor',len(T),'songs sampled',len({x['song'] for x in out}),'versions',len(out),'new',len(new),'dup keys',len(new)-len({x['key'] for x in new}))
print('versions per song',sorted(n.items())); print('GB %.1f hours %.0f'%(sum(x['bytes'] for x in new)/1e9,sum(x['dur'] for x in new)/3600),'compute h %.1f'%(sum(x['dur'] for x in new)/60*1.84/3600))
print('maps in songs with >=4 sampled',sum(shown[s] for s in S if sum(x['song']==s for x in out)>=4))
