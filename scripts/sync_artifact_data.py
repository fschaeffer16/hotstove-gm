#!/usr/bin/env python3
"""Merge the artifact's transactions.json and intel.json into the public clone before a deploy or an artifact republish.

Why: the scheduled news tasks write contract terms, extensions and trade intel to the ARTIFACT (their pushes to the website repo
do not land), while the live-feed robot writes headline-only moves to the REPO. Publishing the repo's copies over the artifact
would wipe the tasks' work, and the website would never get the contract terms.

Usage: sync_artifact_data.py <dir holding the artifact's transactions.json and intel.json> <public clone>
  (get the artifact's two files with the Artifact tool: action "read", paths ["transactions.json","intel.json"])
Rules: a move is the same when type, player(s) and club match. The fuller version wins (a contract beats none; then the longer write-up, less for
"not reported" / "assumed"); a tie goes to the artifact; a move marked owner:true always keeps the repo's version. Moves only one side has are all kept.
intel.json: the artifact's file is taken, except that every owner:true player entry in the repo is kept as the repo has it."""
import json, os, sys
A, PUB = sys.argv[1], sys.argv[2]
ld = lambda p: json.load(open(p, encoding='utf-8'))
key = lambda m: (m.get('type'), m.get('name') or '|'.join(sorted(p['name'] for p in m.get('players', []))), m.get('team', ''))
ta, tr = ld(os.path.join(A, 'transactions.json')), ld(os.path.join(PUB, 'transactions.json'))
def rich(m):
    c = m.get('contract') or {}; t = str(m.get('summary', '')) + ' ' + str(c.get('desc', ''))
    y = [v for v in (c.get('yrs') or {}).values() if isinstance(v, (int, float))]
    return (1000 if c else 0) + len(t) + (150 if len(set(y)) > 1 else 0) - 120 * sum(t.lower().count(w) for w in ('not reported', 'assumed', 'not known')) - (200 if ' To ' in str(m.get('summary', ''))[:40] and len(str(m.get('summary', ''))) < 60 else 0)
ka = {key(m): m for m in ta['moves']}; out, used, up = [], set(), 0
for m in tr['moves']:
    k = key(m); a = ka.get(k); used.add(k)
    # which copy says more (11/30: the artifact's Rasmussen entry, "yearly salaries not reported; spread evenly", replaced the repo's with the real
    # yearly salaries and the no-trade clause): a contract beats none; with a contract on both sides, the fuller write-up wins, and wording that
    # admits a gap ("not reported", "assumed", a bare "To Sign" headline) counts against a copy. A tie goes to the artifact.
    if a and not m.get('owner') and a != m and rich(a) >= rich(m): out.append({**{k: v for k, v in m.items() if k in ('status', 'sid')}, **a}); up += 1
    else: out.append(m)
new = [m for k, m in ka.items() if k not in used]
out += new; out.sort(key=lambda m: m.get('date', ''))
_pos = {(m.get('type'), m.get('name')): m['pos'] for m in tr.get('moves', []) if m.get('pos') not in (None, '', '?')}
for m in out:  # a position filled in here is kept when the artifact's copy of the move still says "?" (12/13: Ruddy Perez, Jeremi Raymond; "?" fails t7)
    if m.get('pos') in (None, '', '?') and (m.get('type'), m.get('name')) in _pos: m['pos'] = _pos[(m.get('type'), m.get('name'))]
tr['moves'] = out; tr['updated'] = max(str(ta.get('updated', '')), str(tr.get('updated', '')))
if ta.get('profiles'): tr['profiles'] = {**tr.get('profiles', {}), **ta['profiles']}
json.dump(tr, open(os.path.join(PUB, 'transactions.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
ia, ir = ld(os.path.join(A, 'intel.json')), ld(os.path.join(PUB, 'intel.json'))
if str(ia.get('updated', '')) >= str(ir.get('updated', '')):
    lst = lambda d: list(d['players'].values()) if isinstance(d['players'], dict) else d['players']
    own = {e['name']: e for e in lst(ir) if e.get('owner')}
    merged = [own.pop(e['name'], e) for e in lst(ia)] + list(own.values())
    for e in merged:  # untouchable is the owner's call (11/24): a public denial is listening at a high price
        if e.get('status') == 'untouchable' and not e.get('owner') and not e.get('ntc'): e.update(status='listening', price='high', denied=True)
    ia['about'] = ir.get('about', ia.get('about'))
    for c, t in (ir.get('teams') or {}).items():  # an owner note on a club (owner: true) keeps its collect list and note
        if t.get('owner'):
            n = ia.setdefault('teams', {}).setdefault(c, {}); n['owner'] = True
            if t.get('collect'): n['collect'] = t['collect']
            # keep the owner's own sentence(s) in the club note, whatever the news tasks have written since ("Owner note (11/28): ..." was dropped on 11/28
            # because this test was case-sensitive). The tasks' text stays; the owner's part is appended when it is missing.
            tn = t.get('note', ''); i = tn.lower().find('owner note')
            if i >= 0:
                part = tn[i:].strip()
                if part.lower() not in n.get('note', '').lower(): n['note'] = (n.get('note', '').strip() + ' ' + part).strip()
    ia['players'] = {e['name']: e for e in merged} if isinstance(ir['players'], dict) else merged
    if 'OWNER NOTES' in str(ir.get('about')) and 'OWNER NOTES' not in str(ia.get('about')): ia['about'] = ir['about']
    json.dump(ia, open(os.path.join(PUB, 'intel.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('intel: took the artifact copy, kept', len([e for e in merged if e.get('owner')]), 'owner entries')
else: print('intel: repo copy is newer, left alone')
print('moves:', len(out), '| richer versions taken from the artifact:', up, '| new from the artifact:', len(new))

# Notes written in the repo that the artifact does not have yet (scripts/intel_keep.json). The artifact's intel.json wins above, which used to wipe
# a club note added here on the same day (11/30: the Padres note after their five signings). Each entry is re-applied only when its marker text is missing.
kf = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'intel_keep.json')
if os.path.exists(kf):
    K = ld(kf); fp = os.path.join(PUB, 'intel.json'); I = ld(fp); n = 0
    for k in K.get('teams', []):
        t = I.setdefault('teams', {}).setdefault(k['code'], {})
        if k['marker'] not in t.get('note', ''):
            t['note'] = (t.get('note', '').rstrip() + k['append']).strip(); n += 1
            if k.get('src') and isinstance(t.get('src'), list) and k['src'] not in t['src']: t['src'].append(k['src'])
        if k.get('wants_remove') and isinstance(t.get('wants'), list):
            w = [x for x in t['wants'] if x not in k['wants_remove']]
            if w != t['wants']: t['wants'] = w; n += 1
    P = list(I['players'].values()) if isinstance(I['players'], dict) else I['players']
    for k in K.get('players', []):
        hit = [e for e in P if e.get('name') == k['name']]
        if not hit and k.get('add') and isinstance(I['players'], list):
            e = dict(name=k['name']); e.update(k['set']); I['players'].append(e); n += 1
        for e in hit:
            if not e.get('owner') and k['marker'] not in str(e.get('note', '')):
                e.update(k['set']); [e.pop(x, None) for x in k.get('drop', [])]; n += 1
    if n:
        json.dump(I, open(fp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1); print('intel: re-applied', n, 'repo notes the artifact did not have')
