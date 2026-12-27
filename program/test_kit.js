// Local MusicKit test double, never loads Apple's library or opens a real window.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const script=fs.readFileSync(__dirname+'/kit.js','utf8');
function setup(existing=true,reconnect=false){
 let submissions=[],intervals=[],timeouts=[],events={},controls={apple:{disabled:true},cancel:{hidden:true},message:{},'apple-form':{elements:{token:{}},submit(){submissions.push(this.elements.token.value)}}};
 let sdk={isAuthorized:false,musicUserToken:'',authorize(){return new Promise(()=>{})},unauthorize(){this.isAuthorized=false}};
 let window={open(){return {closed:false,focus(){},close(){this.closed=true}}}};
 let lib={configure:async()=>{},getInstance:()=>sdk};
 let c={window,document:{getElementById:n=>controls[n],addEventListener:(e,fn)=>events[e]=fn},navigator:{userAgent:'Desktop',platform:'Linux'},developer:'fake',reconnect,MusicKit:lib,Promise,Date,setInterval:fn=>(intervals.push(fn),fn),clearInterval(){},setTimeout:fn=>(timeouts.push(fn),fn),clearTimeout(){}};
 if(existing)window.MusicKit=lib;
 vm.createContext(c);vm.runInContext(script,c);
 return {c,sdk,window,controls,events,submissions,intervals,timeouts,lib};
}
(async()=>{
 let x=setup();await new Promise(setImmediate);assert.equal(x.controls.apple.disabled,false);
 x.controls.apple.onclick();x.sdk.musicUserToken='invented-token';x.sdk.isAuthorized=true;x.intervals[0]();assert.deepEqual(x.submissions,['invented-token']);
 x=setup(false);x.c.musicKitLoadFailed();assert.match(x.controls.message.textContent,/could not load/);assert.equal(x.controls.apple.textContent,'Connect');assert.equal(x.controls.apple.disabled,true);
 x.window.MusicKit=x.lib;await x.events.musickitloaded();assert.equal(x.controls.apple.disabled,true);assert.match(x.controls.message.textContent,/could not load/);
 x=setup(false,true);x.c.musicKitLoadFailed();assert.equal(x.controls.apple.textContent,'Reconnect');assert.equal(x.controls.apple.disabled,true);
 x=setup(false);x.window.MusicKit=x.lib;await x.events.musickitloaded();assert.equal(x.controls.apple.disabled,false);assert.equal(x.controls.message.textContent,'');assert.equal(x.controls.apple.textContent,'Connect');
 x.sdk.authorize=function(){x.window.open();return new Promise(()=>{})};x.window.open=()=>null;x.controls.apple.onclick();x.intervals[0]();assert.match(x.controls.message.textContent,/window was blocked/);
 x=setup(true,true);await new Promise(setImmediate);x.sdk.isAuthorized=true;x.controls.apple.onclick();await new Promise(setImmediate);assert.match(x.controls.message.textContent,/Ready to authorize again/);
 console.log('MusicKit synthetic lifecycle checks passed');
})().catch(e=>{console.error(e);process.exitCode=1});
