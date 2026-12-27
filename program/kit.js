const b=document.getElementById('apple'),c=document.getElementById('cancel'),f=document.getElementById('apple-form'),m=document.getElementById('message');
let kit,loadFailed=false,loading=false,active=false,win,started,closed=0,blocked=false,reset=reconnect,timer,restore,attempt=0;
const mobile=/iPhone|iPad|iPod/.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
function clean(){active=false;clearInterval(timer);if(restore)restore();restore=null;c.hidden=true}
function fail(s){clean();b.textContent='Try again';b.disabled=!kit;m.textContent=s}
function musicKitLoadFailed(){if(!kit){loadFailed=true;clean();b.textContent=reconnect?'Reconnect':'Connect';b.disabled=true;m.textContent='MusicKit could not load. Reload the page to retry.'}}
const loadTimer=setTimeout(musicKitLoadFailed,8000);
async function ready(){if(loadFailed||kit||loading||!window.MusicKit)return;loading=true;try{await MusicKit.configure({developerToken:developer,app:{name:'Needle'}});if(loadFailed)return;kit=MusicKit.getInstance();clearTimeout(loadTimer);b.disabled=false;b.textContent=reconnect?'Reconnect':'Connect';m.textContent=''}catch(e){musicKitLoadFailed()}finally{loading=false}}
document.addEventListener('musickitloaded',ready);
ready();
function send(token){if(!active||typeof token!=='string'||!token)return;clean();m.textContent='Checking your listening history…';b.textContent='Connecting…';b.disabled=true;f.elements.token.value=token;f.submit()}
function blockedMessage(){return mobile?'Safari blocked the Apple Music tab. Allow pop-ups for Needle and try again.':'The Apple Music window was blocked. Allow pop-ups for this site, then try again.'}
function authorizationFailed(){if(blocked)fail(blockedMessage());else fail('MusicKit did not finish authorization. Allow the Apple Music pop-up and try again.')}
b.onclick=()=>{
 if(active){if(win&&!win.closed)win.focus();return}
 if(!kit)return;
 if(reset&&kit.isAuthorized){b.disabled=true;m.textContent='Resetting Apple Music authorization…';Promise.resolve().then(()=>kit.unauthorize()).then(()=>{reset=false;b.disabled=false;m.textContent='Ready to authorize again.';b.textContent='Connect'}).catch(authorizationFailed);return}
 reset=false;active=true;let current=++attempt;started=Date.now();closed=0;win=null;blocked=false;c.hidden=false;b.textContent='Show Apple Music';m.textContent='Finish signing in on the Apple Music tab, then return here.';
 const open=window.open;window.open=function(...args){if(mobile)args[2]='';let w=open.apply(window,args);win=w;blocked=!w;return w};restore=()=>{window.open=open};
 try{Promise.resolve(kit.authorize()).then(token=>{if(!active||attempt!==current)return;if(typeof token==='string'&&token)send(token);else if(kit.isAuthorized&&kit.musicUserToken)send(kit.musicUserToken);else if(!win&&!blocked)fail('Apple Music did not return a user token. Try again.')}).catch(()=>{if(active&&attempt===current)authorizationFailed()})}catch(e){authorizationFailed();return}
 timer=setInterval(()=>{if(!active)return;if(kit.isAuthorized&&kit.musicUserToken)return send(kit.musicUserToken);if(blocked)return fail(blockedMessage());if(win&&win.closed){closed=closed||Date.now();if(Date.now()-closed>=3000)return fail('The Apple Music window closed without returning permission. Try again.')}else closed=0;if(!win&&Date.now()-started>=8000)return fail('No Apple Music tab opened. Try again, or reload this page to refresh MusicKit.');if(Date.now()-started>=90000)return fail('Apple Music did not respond. Check for an Apple Music tab, then try again.')},200);
};
c.onclick=()=>{if(win&&!win.closed)win.close();fail('Connection canceled.')};
