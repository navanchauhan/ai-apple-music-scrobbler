import html,json,datetime,urllib.parse
from pathlib import Path
from model import *
ROOT=Path(__file__).resolve().parent
def h(s):return html.escape(str(s),quote=True)
def query(**kw):return '?'+urllib.parse.urlencode(kw)
def fmt(t,always=False):
    if not t:return '—'
    d=datetime.datetime.fromtimestamp(t);prefix=d.strftime('%b %-d, ') if always or d.date()!=datetime.date.today() else ''
    return prefix+d.strftime('%-I:%M %p')
def zone():return datetime.datetime.now().astimezone().tzname()
copy=(ROOT/'assets/copy.md').read_text()
notices={p.split('|')[1].strip().strip('`'):p.split('|')[2].strip() for p in copy.splitlines() if p.startswith('| ') and len(p.split('|'))==4}
def button(op,label,disabled=False,extra=''):
    return f'<button name="op" value="{op}" {"disabled" if disabled else ""} {extra}>{h(label)}</button>'
def form(base,op,label,disabled=False,extra=''):
    return f'<form method="post" action="/action{"?demo=1" if base=="/demo" else ""}">{button(op,label,disabled,extra)}</form>'
def disc(p,label='Now Playing',estimated=False):
    art=p.get('Art','');u=urllib.parse.urlsplit(art);host=u.hostname or '';art=art if u.scheme=='https' and (host.endswith('.mzstatic.com') or host.endswith('.last.fm') or host in ('lastfm.freetls.fastly.net','lastfm-img2.akamaized.net')) else ''
    return f'<section class="playing"><div class="disc {"spin" if label=="Now Playing" else ""}" aria-hidden="true">{f"<img src={chr(34)}{h(art)}{chr(34)} alt={chr(34)}{chr(34)} referrerpolicy={chr(34)}no-referrer{chr(34)} onerror={chr(34)}this.remove(){chr(34)}>" if art else ""}</div><div><h2>{label}</h2><b>{h(p.get("Title",""))}</b> by {h(p.get("Artist",""))}'+(f' · <i>{h(p["Album"])}</i>' if p.get('Album') else '')+('<small>Estimated from Apple Music</small>' if estimated else '')+'</div></section>'
def demo():
    t=now();r=record(json.loads((ROOT/'fixtures/listener.json').read_text())['record']);r.update(Apple='demo',Last='demo',Username='listener',Checked=t,Activity=t,LastPoll=t)
    r['Recent']=r['Recent'][:10]
    for i,p in enumerate(r['Recent']):p['Time']=t-260*(i+1)
    r['Window']=[dict(p) for p in r['Recent'][:3]]+[dict(r['Window'][2],Time=t-3900),dict(r['Window'][3],Time=0),dict(r['Window'][4],Time=0)]
    return r
def render(app,r,base,q,night=False,signed=False,return_path=None):
    demo_mode=base=='/demo';landing=not signed and not demo_mode
    view=q.get('view','journal');view=view if view in ('journal','review','connections') else 'journal'
    if not landing and not connected(r):view='connections'
    title={'journal':'Listening journal','review':'Review history','connections':'Connections'}[view]
    if landing:title='Apple Music to Last.fm'
    heading='A journal for Apple Music' if landing else title
    out=[f'<main class="{"landing" if landing else view}"><h1>{heading}</h1>']
    if not landing and view=='connections' and not demo_mode and not app.applekey and (not r['Apple'] or r['Issue']=='Reconnect Apple Music'):out.append('<p role="status">Check the Apple Music signing key.</p>')
    elif q.get('notice') in notices:out.append(f'<p role="status">{h(notices[q["notice"]])}</p>')
    if r['Issue']:out.append(f'<p role="status">{h(r["Issue"])}</p>')
    local=not landing and connected(r) and (app.local() or r['LocalScan']) and not demo_mode
    if local:out.append('<p role="status">Local matching only. Needle can check its own records, but plays from other scrobblers may be counted twice.</p>')
    if landing:
        out.append('<p>Needle adds the songs you play on Apple Music to your Last.fm profile. Each entry in your listening history is called a <i>scrobble</i>.</p>')
        if 'setup' in q:out.append('<p role="status">To enable sign-in, configure WorkOS, Apple Music and Last.fm using the <a href="https://github.com/navanchauhan/ai-apple-music-scrobbler">setup guide</a> and restart Needle.</p>')
        out.append('<p><a href="/api/login"><b>Sign in to Needle</b></a> or <a href="/demo">browse a sample journal</a>.</p><h2 id="how">How it works</h2><ol><li>Connect Apple Music so Needle can read your listening history.</li><li>Link your Last.fm account and give Needle permission to add scrobbles.</li><li>Listen as usual. Needle checks for new plays and checks for duplicates using Last.fm history when available or its own records otherwise, even when this page is closed.</li></ol><h2 id="questions">Frequently asked questions</h2>')
        for line in copy.splitlines():
            if line.startswith('> **') and '?**' in line:
                a,b=line[4:].split('**',1);out.append(f'<details><summary>{h(a)}</summary><p>{h(b.strip()).replace("*","")}</p></details>')
    elif view=='connections':
        out.append('<p>Needle reads your Apple Music history and sends new plays to Last.fm.</p><dl>')
        for k,label in [('Apple','Apple Music'),('Last','Last.fm')]:
            expired=r['Issue']=='Reconnect '+label;need=not r[k] or expired
            status='Permission expired' if expired else ('Connected as @'+r['Username'] if k=='Last' else 'Connected') if r[k] else 'Not connected'
            if k=='Apple' and need and not app.applekey:status='Unavailable'
            out.append(f'<div><dt>{label}</dt><dd>{h(status)}')
            if need and k=='Last':out.append(form(base,'last','Reconnect' if expired else 'Connect'))
            if need and k=='Apple' and app.applekey:out.append(f'<form id="apple-form" method="post" action="/action"><input type="hidden" name="op" value="apple"><input type="hidden" name="token"><button type="button" id="apple" disabled>{"Reconnect" if expired else "Connect"}</button><button type="button" id="cancel" hidden>Cancel connection</button><span id="message" role="status"></span></form><noscript>Enable JavaScript to connect with Apple Music.</noscript><script>const developer={json.dumps(app.jwt(True))},reconnect={str(expired).lower()};</script><script src="/kit.js"></script><script async src="https://js-cdn.music.apple.com/musickit/v3/musickit.js" onerror="musicKitLoadFailed()"></script>')
            out.append('</dd></div>')
        out.append('</dl>')
        if connected(r) and not demo_mode:
            sharing=r['PublishNowPlaying'];out.append(f'<h2>Now Playing on Last.fm</h2><p>Show new tracks on your Last.fm profile as Needle detects them. Skipped songs may appear briefly. Apple can report plays late, so Needle skips updates after long gaps and when several tracks arrive together.</p><div class="sharing"><span>Sharing is {"on" if sharing else "off"}</span>'+form(base,'disable-playing' if sharing else 'enable-playing','Stop sharing' if sharing else 'Share Now Playing')+'</div>')
        out.append(f'<h2>Listening history</h2><p>Use the same Apple Music account on each device and turn on <i>Use Listening History</i>. If a play is missing, <a href="{base}?view=review">review your recent tracks</a>.</p>')
        if not demo_mode:out.append('<details><summary>Disconnect services</summary><form method="post" action="/action"><label><input type="checkbox" name="confirm" value="yes" required> Clear Needle’s music data and credentials. Last.fm plays will remain.</label>'+button('disconnect','Disconnect')+'</form></details>')
    elif view=='journal':
        t=now();i=activity_interval(r,t);cadence='Paused' if r['Paused'] else 'Offline' if offline(r) else 'Checks about every '+(f'{i} seconds' if i<60 else f'{i//60} minutes' if i<=3600 else '60 minutes')
        out.append(f'<p class="meta">{r["Total"]:,} scrobbles sent · Last checked {fmt(r["Checked"])} · {cadence}</p><div class="actions">'+form(base,'sync','Sync now',r['Paused'] or offline(r))+form(base,'resume' if r['Paused'] else 'pause','Resume syncing' if r['Paused'] else 'Pause syncing',offline(r))+'</div>')
        n=sum(bool(held(p,t)) for p in r['Window'])
        if n:out.append(f'<p><a href="{base}?view=review">{n} held for review</a>.</p>')
        if demo_mode and not r['Paused']:out.append(disc(dict(Title='Marble Static',Artist='The Harbour Clocks',Album='Slow Ferries')))
        elif not r['Paused'] and not offline(r):out.append('<div id="live"></div><script src="/live.js"></script>')
        out.append('<div class="tablehead"><h2>Recent scrobbles</h2>')
        f=q.get('filter','');rows=[p for p in sorted(r['Recent'],key=lambda p:p.get('Time',0),reverse=True)  if not f or any(f.lower() in p.get(k,'').lower() for k in ('Title','Artist','Album'))]
        out.append(f'<form class="filter"><label>Filter tracks, artists and albums <input name="filter" aria-label="Filter tracks, artists and albums" placeholder="Track, artist or album" value="{h(f)}"></label><button>Filter</button>'+ (f'<a href="{base}">Clear</a>' if f else '')+'</form></div>')
        if not rows:out.append('<p>No tracks match your filter.</p>' if f else f'<p>Your next scrobbles will appear here. To add earlier plays, <a href="{base}?view=review">review your history</a>.</p>')
        else:
            pages=(len(rows)+7)//8
            try:page=max(1,min(pages,int(q.get('page',1))))
            except ValueError:page=1
            out.append('<table aria-label="Recent scrobbles"><thead><tr><th>Track</th><th>Artist</th><th>Album</th><th>Played</th></tr></thead><tbody>')
            for p in rows[(page-1)*8:page*8]:out.append(f'<tr><td><span class="track">{h(p["Title"])}</span><small class="compact">{h(p["Artist"])} · <i>{h(p["Album"])}</i></small></td><td>{h(p["Artist"])}</td><td><i>{h(p["Album"] or "—")}</i></td><td>{fmt(p["Time"])}</td></tr>')
            out.append('</tbody></table><div class="pagination">'+(f'<a href="{base}{h(query(page=page-1,filter=f))}">Previous</a>' if page>1 else '')+f'<span>Page {page} of {pages}</span>'+(f'<a href="{base}{h(query(page=page+1,filter=f))}">Next</a>' if page<pages else '')+'</div>')
        out.append(f'<p class="meta">Play times are estimates, shown in {h(zone())}</p>')
    else:
        n=sum(bool(held(p,now())) for p in r['Window'])
        if n:out.append(f'<p>Needle held {n} plays. Compare history, then select only the tracks you listened to for at least half their length or four minutes, whichever came first.</p>')
        out.append('<p>'+('Compare Apple Music with Needle’s records. Check your Last.fm profile before adding a play.' if local else 'Compare the tracks available from Apple Music with your last 14 days on Last.fm. Select only the missing plays you recognize.')+'</p>')
        if r['Paused']:out.append('<p>Resume syncing first.</p>')
        show=demo_mode or 'scan' in q
        out.append(form(base,'scan','Compare again' if show else 'Compare history',r['Paused']))
        if show:
            out.append(f'<h2>Recent plays</h2><p class="suggested">Suggested times are estimates. Enter missing times in {h(zone())}.</p><form method="post" action="/action{"?demo=1" if demo_mode else ""}"><table aria-label="Compared plays"><thead><tr><th>Track and artist</th><th>Match</th><th>Played</th></tr></thead><tbody>')
            for p in r['Window']:
                s=p.get('Status','');allowed=s in ('Missing','Time needed');d='Dismissed' if p.get('Dismissed') else p.get('Decision','');key=h(p['Key']);ts=p.get('Time')
                tm=fmt(ts,True) if s!='Time needed' else f'<input type="datetime-local" aria-label="Played time for {h(p["Title"])}" name="time-{key}">'
                out.append(f'<tr><td><label><input type="checkbox" name="play" value="{key}" {"disabled" if not allowed else ""}><span class="track">{h(p["Title"])}</span><small><i>{h(p["Artist"])}</i></small></label></td><td>{h("No local match" if local and s=="Missing" else s)}'+(f'<small>{h(d)}</small>' if d and d!=s and d!='Estimated play' and not p.get('Done') else '')+f'</td><td>{tm}</td></tr>')
            out.append('</tbody></table>')
            if not r['Window']:out.append('<p>No plays available. Check again after listening.</p>')
            if local:out.append('<label><input type="checkbox" name="local-check" value="yes"> I checked that these plays are missing from Last.fm.</label>')
            out.append('<div class="actions">'+button('import','Add selected',r['Paused'])+button('dismiss','Dismiss selected held plays')+'<small>Add up to 50 plays at a time</small></div></form>')
        out.append('<details><summary>How does Needle match plays?</summary><p>Needle compares artists, titles and estimated start times. It holds back possible matches to avoid counting a play twice and checks again before sending your selection.</p></details>')
    out.append('</main>')
    nav=[('How it works','#how'),('Questions','#questions'),('Demo journal','/demo')] if landing else [(v,base+'?view='+k) for k,v in [('journal','Listening journal'),('review','Review history'),('connections','Connections')] if connected(r) or k=='connections']
    rail='<aside><a class="brand" href="'+base+'">Needle</a><nav aria-label="Contents">'+''.join(f'<a href="{u}"'+(' aria-current="page"' if not landing and v==title else '')+f'>{v}</a>' for v,u in nav)+'</nav><footer>'
    identity='<span>By <a href="https://web.navan.dev/">Navan</a></span>' if landing else '<span>Demo account</span>' if demo_mode else f'<span>@{h(r["Username"])}</span>' if r['Username'] else ''
    exit_link='<a href="/api/login">Sign in</a>' if landing else '<a href="/">Exit demo</a>' if demo_mode else form(base,'logout','Sign out')
    rail+=identity+f'<div class="footer-actions"><form method="post" action="/action{"?demo=1" if demo_mode else ""}"><input type="hidden" name="return" value="{h(urllib.parse.urlsplit(return_path).query if return_path is not None else urllib.parse.urlencode(q))}">'+button('theme','Day mode' if night else 'Night mode')+'</form>'+exit_link+'</div></footer></aside>'
    return '<!doctype html><html lang="en" '+('class="night"' if night else '')+'><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Needle · '+title+'</title><link rel="stylesheet" href="/style.css"></head><body>'+rail+''.join(out)+'</body></html>'
