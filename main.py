<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>JARVESH AI</title>

<style>
*{box-sizing:border-box}
body{margin:0;background:#080f1b;color:#eaf2ff;font-family:Segoe UI,Arial;min-height:100vh;display:grid;place-items:center;padding:16px}
.app{width:min(1100px,100%);height:94vh;min-height:580px;background:#101b2b;border:1px solid #29415e;border-radius:18px;display:grid;grid-template-columns:1fr 260px;overflow:hidden}
main{display:flex;flex-direction:column;min-width:0;min-height:0}
.top{padding:18px;border-bottom:1px solid #29415e;display:flex;justify-content:space-between;align-items:center}
.brand{font-size:25px;font-weight:800;color:#36b7ff;letter-spacing:2px}
.muted{color:#9ab0c9;font-size:12px}
.chat{padding:20px;overflow-y:auto;flex:1;min-height:0;scroll-behavior:auto;overscroll-behavior:contain}
.msg{padding:12px 15px;border-radius:13px;margin:0 0 13px;max-width:85%;white-space:pre-wrap;line-height:1.45;overflow-wrap:anywhere}
.bot{background:#1b2b40}
.user{background:#075985;margin-left:auto}
.who{font-size:11px;color:#7dd3fc;font-weight:bold;margin-bottom:4px}
.bar{display:flex;gap:8px;padding:14px;border-top:1px solid #29415e}
.bar input{flex:1;min-width:0;padding:12px;background:#091321;color:white;border:1px solid #35506f;border-radius:9px}
.btn{background:#168bd0;color:white;border:0;border-radius:9px;padding:10px 14px;font-weight:bold;cursor:pointer}
.green{background:#176b4d}
.red{background:#a83245}
aside{padding:18px;background:#0b1523;border-left:1px solid #29415e;overflow:auto}
aside h3{font-size:13px;color:#36b7ff}
aside button{display:block;width:100%;text-align:left;margin:7px 0;padding:10px;background:#14243a;color:white;border:1px solid #29415e;border-radius:8px;cursor:pointer}
aside small{display:block;color:#9ab0c9}
.panel{display:none;padding:12px;background:#091321;border-top:1px solid #29415e;max-height:48vh;overflow:auto}
.panel video{width:100%;max-height:260px;object-fit:contain;background:#000;border-radius:10px}
.panel canvas{display:none}
.panelStatus{color:#36b7ff;margin:8px 0;font-size:14px}
.modeButtons{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}
.output{width:100%;min-height:45px;background:#101b2b;color:white;border:1px solid #35506f;border-radius:8px;padding:10px;margin:8px 0;overflow-wrap:anywhere}
.camera-fullscreen{display:none;position:fixed;inset:0;z-index:99999;background:#050b14;padding:18px;grid-template-columns:minmax(0,1fr) 145px;gap:15px}
.camera-fullscreen.active{display:grid}
.camera-view{min-width:0;display:flex;flex-direction:column;align-items:center;justify-content:center}
.camera-title{color:#36b7ff;font-size:21px;font-weight:bold;margin-bottom:12px;text-align:center}
.live-result{width:100%;padding:13px;background:#14243a;border:1px solid #29415e;border-radius:10px;color:#36b7ff;font-size:21px;font-weight:bold;margin-bottom:12px;overflow-wrap:anywhere}
.live-description{font-size:13px;color:#c2d5e9;margin-top:5px}
.camera-view video{width:100%;height:calc(100vh - 145px);object-fit:contain;background:#000;border-radius:12px}
.camera-controls{display:flex;flex-direction:column;justify-content:center;gap:15px}
.camera-controls button{padding:15px 7px;font-size:14px}
.camera-controls .muted{line-height:1.5}
.hidden-source{position:fixed;width:1px;height:1px;opacity:0;pointer-events:none;left:-10px;top:0}
.mobile-command-btn{display:none;background:#14243a;color:#7dd3fc;border:1px solid #36b7ff;border-radius:8px;padding:9px 11px;font-weight:bold;cursor:pointer;white-space:nowrap}

@media(max-width:700px){
.app{grid-template-columns:1fr;height:96vh;min-height:0;position:relative}
.mobile-command-btn{display:inline-flex;align-items:center;justify-content:center}
.side{display:none;position:fixed;z-index:100001;top:76px;right:10px;width:min(300px,calc(100vw - 20px));height:calc(100dvh - 90px);max-height:600px;border:1px solid #36b7ff;border-radius:12px;box-shadow:0 12px 35px #000b;padding:15px}
.side.mobile-open{display:block;overflow-y:auto}
.top{padding:12px;gap:8px}
.brand{font-size:20px}
.bar{padding:8px}
.camera-fullscreen{grid-template-columns:minmax(0,1fr) 90px;padding:8px;gap:7px}
.camera-title{font-size:16px}
.live-result{font-size:16px;padding:9px}
.camera-view video{height:calc(100vh - 145px)}
.camera-controls button{font-size:11px;padding:12px 4px}
}

/* NEW JARVESH FEATURES */
.feature-panel{display:none;padding:14px;background:#091321;border-top:1px solid #29415e;max-height:48vh;overflow:auto}
.feature-panel h3{margin:3px 0 10px;color:#36b7ff}
.feature-panel input,.feature-panel textarea{width:100%;padding:11px;background:#101b2b;color:#fff;border:1px solid #35506f;border-radius:8px;margin:7px 0}
.feature-panel video{width:100%;max-height:280px;object-fit:contain;background:#000;border-radius:10px}
.feature-panel canvas{max-width:100%;border-radius:8px}
.feature-actions{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}
.feature-result{white-space:pre-wrap;overflow-wrap:anywhere;background:#14243a;border:1px solid #29415e;padding:11px;border-radius:8px;margin-top:8px;min-height:40px}
.avatar-panel{display:none;padding:18px;text-align:center;background:radial-gradient(circle,#17385b,#091321 70%);border-top:1px solid #29415e}
.avatar-face{width:150px;height:150px;margin:8px auto 14px;border:3px solid #36b7ff;border-radius:50%;background:linear-gradient(145deg,#163b60,#07111f);box-shadow:0 0 28px #168bd066;position:relative}
.avatar-eyes{position:absolute;top:48px;left:34px;right:34px;display:flex;justify-content:space-between}
.avatar-eyes span{width:13px;height:19px;background:#7dd3fc;border-radius:50%;box-shadow:0 0 10px #36b7ff}
.avatar-mouth{position:absolute;width:38px;height:8px;border-radius:0 0 30px 30px;border-bottom:4px solid #7dd3fc;left:53px;top:96px}
.avatar-panel.talking .avatar-mouth{height:22px;background:#36b7ff33;animation:talk .18s infinite alternate}
@keyframes talk{from{transform:scaleY(.45)}to{transform:scaleY(1)}}
@media(max-width:700px){.feature-panel{max-height:42vh}.avatar-face{width:125px;height:125px}.avatar-eyes{top:39px}.avatar-mouth{left:42px;top:80px}}

/* COLOUR DETECTOR */
.color-select-panel{display:none;padding:14px;background:#091321;border-top:1px solid #29415e}
.color-select-panel h3{color:#36b7ff;margin:4px 0 10px}
.color-select-row{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:9px 0}
.color-select-panel select,.color-select-panel input{padding:10px;background:#101b2b;color:#fff;border:1px solid #35506f;border-radius:8px}
.color-fullscreen{display:none;position:fixed;inset:0;z-index:100000;background:#050b14;padding:12px;grid-template-rows:auto minmax(0,1fr) auto;gap:10px}
.color-fullscreen.active{display:grid}
.color-top{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}
.color-stage{position:relative;min-height:0;display:flex;align-items:center;justify-content:center;overflow:hidden}
.color-stage video{width:100%;height:100%;object-fit:contain;background:#000}
.color-stage canvas{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
.color-bottom{display:flex;justify-content:space-between;gap:10px;align-items:center;flex-wrap:wrap;background:#14243a;border:1px solid #29415e;border-radius:10px;padding:10px}
.color-swatch{width:30px;height:30px;border:2px solid white;border-radius:7px;display:inline-block;vertical-align:middle}
.color-status{color:#7dd3fc;font-weight:bold}

/* PLANT DOCTOR */
.plant-panel{display:none;padding:14px;background:#091321;border-top:1px solid #29415e;max-height:48vh;overflow:auto}
.plant-panel h3{color:#36b7ff;margin:3px 0 10px}
.plant-panel input[type=file]{width:100%;padding:10px;background:#101b2b;color:#fff;border:1px solid #35506f;border-radius:8px;margin:8px 0}
.plant-preview{display:none;max-width:100%;max-height:260px;object-fit:contain;border-radius:8px;margin:8px 0}
#plantCameraVideo{display:none;width:100%;max-height:300px;background:#000;object-fit:contain;border-radius:8px;margin:8px 0}
.plant-marked{display:none;width:100%;max-height:420px;object-fit:contain;background:#000;border-radius:8px;margin:10px 0}
.plant-report{white-space:pre-wrap;overflow-wrap:anywhere;background:#14243a;border:1px solid #29415e;padding:11px;border-radius:8px;margin-top:8px;min-height:40px}

/* CHAT ROOM + VOICE / VIDEO CALL */
#roomPanel{max-height:62vh}
#roomPanel .btn:disabled{opacity:.45;cursor:not-allowed}
.room-messages{height:190px;overflow-y:auto;background:#0b1523;border:1px solid #29415e;border-radius:8px;padding:10px;margin:8px 0}
.room-messages .msg{max-width:92%;margin-bottom:9px;padding:8px 11px}
.room-bar{display:flex;gap:8px;margin:8px 0}
.room-bar input{flex:1;min-width:0;margin:0}
.room-link-box{font-size:12px}
.room-incoming{display:none;background:#14243a;border:1px solid #36b7ff;border-radius:8px;padding:10px;margin:8px 0}
.call-videos{display:none;grid-template-columns:1fr 1fr;gap:8px;margin:8px 0}
.call-videos.active{display:grid}
.call-videos video{width:100%;max-height:200px;background:#000;border-radius:10px;object-fit:contain}
@media(max-width:700px){#roomPanel{max-height:60vh}.call-videos{grid-template-columns:1fr}}
</style>

<script src="https://cdn.jsdelivr.net/npm/@mediapipe/pose/pose.js"></script>
<script src="https://cdn.jsdelivr.net/npm/@mediapipe/camera_utils/camera_utils.js"></script>
<script src="https://cdn.jsdelivr.net/npm/@tensorflow/tfjs@4.17.0/dist/tf.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/@tensorflow-models/coco-ssd@2.2.3/dist/coco-ssd.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/tesseract.js@5/dist/tesseract.min.js"></script>
</head>

<body>

<div class="camera-fullscreen" id="cameraFullscreen">
<div class="camera-view">
<div class="camera-title" id="cameraTitle">JARVESH AI CAMERA</div>
<div class="live-result">
<div id="liveGestureText">Waiting for detection...</div>
<div class="live-description" id="liveDescription">Camera starting...</div>
</div>
<video id="fullCameraVideo" autoplay playsinline muted></video>
</div>
<div class="camera-controls">
<button class="btn red" onclick="stopActiveCamera()">STOP CAMERA</button>
<div class="muted" id="fullCameraStatus">Camera starting...</div>
</div>
</div>

<div class="color-fullscreen" id="colorFullscreen">
  <div class="color-top">
    <div>
      <div class="camera-title">JARVESH COLOUR DETECTOR</div>
      <div class="muted" id="colorSelectedLabel">Selected colour: red</div>
    </div>
    <button class="btn red" onclick="stopColorDetection()">STOP COLOUR AI</button>
  </div>
  <div class="color-stage">
    <video id="colorVideo" autoplay playsinline muted></video>
    <canvas id="colorCanvas"></canvas>
  </div>
  <div class="color-bottom">
    <div><span class="color-swatch" id="colorSwatch"></span> <span id="colorReadout">Waiting for selected colour...</span></div>
    <div class="color-status" id="colorStatus">Starting camera...</div>
  </div>
</div>

<div class="app">
<main>
<header class="top">
<div>
<div class="brand">JARVESH</div>
<div class="muted">PERSONAL AI ASSISTANT · WEB EDITION</div>
</div>
<button type="button" class="mobile-command-btn" id="mobileCommandToggle" aria-controls="commandSidebar" aria-expanded="false" onclick="toggleCommandCenter()">☰ COMMANDS</button>
<div>
<span id="status" class="muted">● ONLINE</span><br>
<select id="voice">
<option value="default">Default voice</option>
<option value="male">Male</option>
<option value="female">Female</option>
</select>
</div>
</header>

<section class="chat" id="chat">
<div class="msg bot">
<div class="who">JARVESH</div>
Hello! I am JARVESH. Type help to see commands.
</div>
</section>

<div class="color-select-panel" id="colorSelectPanel">
<h3>JARVESH COLOUR DETECTOR</h3>
<div class="muted">Choose a colour. JARVESH will find matching areas in the fullscreen camera and draw a box around them.</div>
<div class="color-select-row">
<label for="colorPreset">Choose colour:</label>
<select id="colorPreset" onchange="applyColorPreset()">
<option value="red">Red</option><option value="orange">Orange</option>
<option value="yellow">Yellow</option><option value="lime">Lime</option>
<option value="green">Green</option><option value="cyan">Cyan</option>
<option value="blue">Blue</option><option value="navy">Navy</option>
<option value="purple">Purple</option><option value="magenta">Magenta</option>
<option value="pink">Pink</option><option value="brown">Brown</option>
<option value="white">White</option><option value="grey">Grey</option>
<option value="black">Black</option><option value="custom">Custom colour</option>
</select>
<input type="color" id="customColor" value="#ff0000" aria-label="Pick custom colour" onchange="chooseCustomColor()">
</div>
<div class="feature-actions">
<button class="btn green" onclick="startColorDetection()">START FULLSCREEN CAMERA</button>
<button class="btn red" onclick="closeColorPicker()">CLOSE</button>
</div>
<div class="muted">A short repeating alert sounds while the selected colour is detected. Keep the tab open and allow camera access.</div>
</div>

<div class="panel" id="bodyPanel">
<strong>JARVESH BODY DETECTION AI</strong>
<div class="panelStatus" id="bodyStatus">Camera waiting...</div>
<video id="bodyVideo" class="hidden-source" autoplay playsinline muted></video>
<canvas id="bodyCanvas"></canvas>
</div>

<div class="panel" id="handPanel">
<strong>JARVESH AI HAND GESTURE RECOGNIZER</strong>
<div class="panelStatus" id="handStatus">Mode select karein</div>
<video id="handVideo" class="hidden-source" autoplay playsinline muted></video>
<canvas id="handCanvas"></canvas>
<strong>Detected text:</strong>
<div class="output" id="signOutput">No gesture detected yet</div>
<div class="modeButtons">
<button class="btn" onclick="addSignSpace()">SPACE</button>
<button class="btn" onclick="deleteSignLetter()">DELETE</button>
<button class="btn" onclick="clearSignText()">CLEAR TEXT</button>
<button class="btn green" onclick="speakSignText()">SPEAK TEXT</button>
</div>
<small style="color:#9ab0c9">
AI Gestures: Open Palm, Closed Fist, Pointing Up,
Thumbs Up, Thumbs Down, Victory, I Love You.
This is not a complete ISL translator.
</small>
</div>

<div class="feature-panel" id="objectPanel">
<h3>JARVESH AI OBJECT DETECTION</h3>
<div class="panelStatus" id="objectStatus">Object detection is off.</div>
<video id="objectVideo" autoplay playsinline muted></video>
<canvas id="objectCanvas"></canvas>
<div class="feature-actions"><button class="btn red" onclick="stopObjectDetection()">STOP OBJECT AI</button></div>
<div class="feature-result" id="objectResult">Say or type "object detection" to start.</div>
</div>

<div class="feature-panel" id="imagePanel">
<h3>JARVESH AI IMAGE READER</h3>
<p class="muted">Upload a clear image containing printed or handwritten text.</p>
<input type="file" id="readerFile" accept="image/*">
<div class="feature-actions"><button class="btn" onclick="readUploadedImage()">READ IMAGE</button></div>
<div class="feature-result" id="readerResult">Extracted text will appear here.</div>
</div>

<div class="feature-panel" id="memoryPanel">
<h3>JARVESH SMART MEMORY</h3>
<p class="muted">Yahan likhi baat isi browser mein save hogi. Password ya private details save na karein.</p>
<textarea id="memoryInput" rows="3" placeholder="Example: My favourite subject is Science..."></textarea>
<div class="feature-actions">
<button class="btn green" onclick="saveJarveshMemory()">SAVE MEMORY</button>
<button class="btn" onclick="showJarveshMemory()">VIEW MEMORY</button>
<button class="btn red" onclick="clearJarveshMemory()">CLEAR MEMORY</button>
<button class="btn" onclick="hideFeaturePanels()">CLOSE</button>
</div>
<div class="feature-result" id="memoryResult">Your saved memories will appear here.</div>
</div>

<div class="feature-panel" id="studyPanel">
<h3>JARVESH AI STUDY MODE</h3>
<p class="muted">Ask a school question, request notes, or create a quiz.</p>
<textarea id="studyQuestion" rows="3" placeholder="Example: Explain photosynthesis in simple Hindi..."></textarea>
<div class="feature-actions"><button class="btn" onclick="askStudyMode()">ASK JARVESH</button><button class="btn red" onclick="hideFeaturePanels()">CLOSE</button></div>
</div>

<div class="feature-panel" id="roomPanel">
<h3>JARVESH CHAT ROOM</h3>
<div class="panelStatus" id="roomStatus">Create a room or join one with a link. Maximum 2 users per room.</div>

<div id="roomSetup">
<input id="roomName" maxlength="30" placeholder="Your name" autocomplete="off">
<div class="feature-actions">
<button class="btn green" onclick="createRoom()">CREATE ROOM</button>
</div>
<input id="roomJoinInput" placeholder="Paste room link or room ID" autocomplete="off">
<div class="feature-actions">
<button class="btn" onclick="joinRoomFromInput()">JOIN ROOM</button>
<button class="btn red" onclick="closeRoomPanel()">CLOSE</button>
</div>
</div>

<div id="roomActive" style="display:none">
<div class="muted" id="roomInfo"></div>
<input id="roomLinkBox" class="room-link-box" readonly aria-label="Room link">
<div class="feature-actions">
<button class="btn green" onclick="shareRoomLink()">SHARE LINK</button>
<button class="btn" onclick="copyRoomLink()">COPY LINK</button>
<button class="btn red" onclick="leaveRoom()">LEAVE ROOM</button>
<button class="btn" onclick="closeRoomPanel()">HIDE PANEL</button>
</div>

<div class="room-messages" id="roomMessages"></div>
<form class="room-bar" id="roomForm" onsubmit="return sendRoomMessage(event)">
<input id="roomMessageInput" maxlength="1000" placeholder="Type a message" autocomplete="off">
<button class="btn">SEND</button>
</form>

<div class="room-incoming" id="roomIncoming">
<div id="roomIncomingText">Incoming call</div>
<div class="feature-actions">
<button class="btn green" onclick="acceptRoomCall()">ACCEPT</button>
<button class="btn red" onclick="declineRoomCall()">DECLINE</button>
</div>
</div>

<div class="feature-actions">
<button class="btn green" id="roomVoiceBtn" onclick="startRoomCall('voice')">VOICE CALL</button>
<button class="btn green" id="roomVideoBtn" onclick="startRoomCall('video')">VIDEO CALL</button>
<button class="btn" id="roomMuteBtn" onclick="toggleRoomMute()">MUTE</button>
<button class="btn" id="roomCamBtn" onclick="toggleRoomCamera()">CAMERA OFF</button>
<button class="btn red" id="roomEndBtn" onclick="endRoomCall(true,'Call ended.')">END CALL</button>
</div>
<div class="call-videos" id="roomCallVideos">
<video id="roomRemoteVideo" autoplay playsinline muted></video>
<video id="roomLocalVideo" autoplay playsinline muted></video>
</div>
<div class="muted">Calls use free browser WebRTC. Camera and microphone need browser permission and HTTPS.</div>
</div>
</div>

<div class="plant-panel" id="plantPanel">
<h3>JARVESH PLANT DOCTOR</h3>
<p class="muted">Plant photo upload karein. Scanner visible yellow/brown areas ko mark karke visual observation report banayega. Yeh confirmed disease diagnosis nahi hai.</p>
<div class="feature-actions"><button class="btn" onclick="startPlantCamera()">OPEN CAMERA</button><button class="btn" onclick="capturePlantCamera()">CAPTURE & SCAN</button><button class="btn red" onclick="stopPlantCamera()">STOP CAMERA</button></div>
<video id="plantCameraVideo" autoplay playsinline muted></video><canvas id="plantCameraCanvas" style="display:none"></canvas>
<input type="file" id="plantFile" accept="image/*" capture="environment" onchange="previewPlantImage()">
<img id="plantPreview" class="plant-preview" alt="Plant photo preview">
<div class="feature-actions">
<button class="btn green" onclick="scanPlant()">SCAN PLANT</button>
<button class="btn" onclick="speakPlantReport()">READ REPORT</button>
<button class="btn red" onclick="closePlantDoctor()">CLOSE</button>
</div>
<img id="plantMarked" class="plant-marked" alt="Plant scan with marked areas">
<div class="plant-report" id="plantReport">Choose a plant image and press SCAN PLANT.</div>
</div>

<div class="avatar-panel" id="avatarPanel">
<h3 style="color:#36b7ff">JARVESH 3D-STYLE AI AVATAR</h3>
<div class="avatar-face"><div class="avatar-eyes"><span></span><span></span></div><div class="avatar-mouth"></div></div>
<div class="muted">Your virtual assistant is ready.</div>
<button class="btn red" style="margin-top:12px" onclick="hideFeaturePanels()">CLOSE AVATAR</button>
</div>

<form class="bar" id="form">
<input id="input" placeholder="send a message to jarvesh" autocomplete="off">
<button class="btn">SEND</button>
<button type="button" class="btn green" id="mic">START MIC</button>
</form>
</main>

<aside class="side" id="commandSidebar">
<h3>COMMAND CENTER</h3>
<div id="commands"></div>
<h3>ABOUT</h3>
<small>Creator: Arpit Shukla</small>
<small>Helper: Vinayak Mishra</small>
<h3>IMPORTANT</h3>
<small>Camera and microphone require browser permission. Open this website using HTTPS.</small>
</aside>
</div>

<audio id="roomRemoteAudio" autoplay playsinline></audio>

<script>
// TEXT CLEANER
function cleanText(value){
return String(value??'')
.toLowerCase()
.replace(/[.,!?;:…'"“”‘’()[\]{}<>—–\-_*~`/\\|@#$%^&+=]+$/gu,'')
.trim();
}

// BASIC SETTINGS
const chat=document.getElementById('chat');
const input=document.getElementById('input');

// COMMANDS
const cmds=[
['HELP','help'],
['NAMASTE','namaste'],
['HOW ARE YOU','how are you'],
['YOUR NAME','your name'],
['CREATOR','creator'],
['TIME','time'],
['DATE','date'],
['YOUTUBE','open youtube'],
['GOOGLE','open google'],
['GITHUB','open github'],
['CHATGPT','open chatgpt'],
['SEARCH','search python tutorial'],
['BODY LANGUAGE','body language'],
['STOP BODY','stop body'],
['HAND GESTURE','hand gesture'],
['SIGN LANGUAGE','sign language'],
['STOP HAND','stop hand'],
['JOKE','joke'],
['CLEAR CHAT','clear chat'],
['OBJECT DETECTION','object detection'],
['STOP OBJECT AI','stop object detection'],
['IMAGE READER','image reader'],
['STUDY MODE','study mode'],
['3D AVATAR','avatar'],
['WEB SEARCH','search latest AI news'],
['COLOUR DETECTOR','colour detect'],
['STOP COLOUR AI','stop color detection'],
['PLANT DOCTOR','plant doctor'],
['PLANT SCAN','plant scan'],
['SMART MEMORY','smart memory'],
['CHAT ROOM','chat room']
];

cmds.forEach(([label,cmd])=>{
let b=document.createElement('button');
b.innerHTML=label+'<small>'+cmd+'</small>';
b.onclick=()=>{
if(cmd==='smart memory'){
showFeaturePanel('memoryPanel');
showJarveshMemory();
toggleCommandCenter(true);
return;
}
input.value=cleanText(cmd);
toggleCommandCenter(true);
document.getElementById('form').requestSubmit();
};
document.getElementById('commands').appendChild(b);
});

// MOBILE COMMAND CENTER MENU
function toggleCommandCenter(forceClose=false){
 const panel=document.getElementById('commandSidebar');
 const toggle=document.getElementById('mobileCommandToggle');
 if(!panel||!toggle)return;
 const shouldOpen=forceClose?false:!panel.classList.contains('mobile-open');
 panel.classList.toggle('mobile-open',shouldOpen);
 toggle.setAttribute('aria-expanded',String(shouldOpen));
}
window.addEventListener('resize',()=>{
 if(window.innerWidth>700)toggleCommandCenter(true);
});

// CHAT AUTO SCROLL
function scrollChat(){
requestAnimationFrame(()=>{
chat.scrollTop=chat.scrollHeight;
});
}

function add(who,msg){
msg=String(msg??'');
who=String(who??'').toLowerCase().trim();

let d=document.createElement('div');
d.className='msg '+(who==='you'?'user':'bot');

let n=document.createElement('div');
n.className='who';
n.textContent=who;

let t=document.createElement('div');
t.textContent=msg;

d.append(n,t);
chat.appendChild(d);

scrollChat();
setTimeout(scrollChat,150);
setTimeout(scrollChat,400);
}

// VOICE OUTPUT
let micEnabled=false;
let micBusy=false;
let rec=null;
let restartTimer=null;
let isSpeaking=false;

function say(msg){
if(!window.speechSynthesis)return;

isSpeaking=true;
const avatar=document.getElementById('avatarPanel');
if(avatar)avatar.classList.add('talking');

if(rec&&micBusy){
try{rec.stop();}catch(e){}
}

const speechText=String(msg??'');
let u=new SpeechSynthesisUtterance(speechText);
const hasHindi=/[\u0900-\u097F]/.test(speechText);
const hasLatin=/[A-Za-z]/.test(speechText);
u.lang=hasHindi?'hi-IN':'en-IN';

let vs=speechSynthesis.getVoices()
.filter(v=>v.lang.toLowerCase().startsWith(hasHindi?'hi':'en'));

let mode=document.getElementById('voice').value;

if(mode==='female'){
u.voice=vs.find(v=>/female|swara|kalpana/i.test(v.name))||vs[0];
}else if(mode==='male'){
u.voice=vs.find(v=>/male|madhur/i.test(v.name))||vs[0];
}else{
u.voice=vs[0];
}

u.onend=()=>{
isSpeaking=false;
if(avatar)avatar.classList.remove('talking');
if(micEnabled)scheduleMicRestart(700);
};

u.onerror=()=>{
isSpeaking=false;
if(avatar)avatar.classList.remove('talking');
if(micEnabled)scheduleMicRestart(700);
};

speechSynthesis.cancel();
speechSynthesis.speak(u);
}

// FULL SCREEN CAMERA
let activeCamera=null;

function openFullCamera(videoId,title){
const source=document.getElementById(videoId);
const display=document.getElementById('fullCameraVideo');

document.getElementById('cameraTitle').textContent=cleanText(title);
document.getElementById('cameraFullscreen').classList.add('active');

display.srcObject=source.srcObject;
display.play().catch(console.error);

activeCamera=videoId;
document.getElementById('fullCameraStatus').textContent='camera on';
}

function updateLiveCamera(text,description){
document.getElementById('liveGestureText').textContent=String(text??'');
document.getElementById('liveDescription').textContent=String(description??'');
}

function closeFullCamera(){
const overlay=document.getElementById('cameraFullscreen');
const display=document.getElementById('fullCameraVideo');

overlay.classList.remove('active');
display.pause();
display.srcObject=null;
activeCamera=null;
}

function stopActiveCamera(){
if(activeCamera==='bodyVideo'){
stopBody();
add('jarvesh','body camera stopped');
}else if(activeCamera==='handVideo'){
stopHand();
add('jarvesh','hand ai camera stopped');
}else{
closeFullCamera();
}
}

// BODY DETECTION AI
let bodyCamera=null;
let poseModel=null;
let bodyRunning=false;
let bodyStream=null;

async function startBody(){
if(bodyRunning)return;

document.getElementById('bodyPanel').style.display='block';
document.getElementById('bodyStatus').textContent='requesting camera permission';

try{
const video=document.getElementById('bodyVideo');

bodyStream=await navigator.mediaDevices.getUserMedia({
video:true,audio:false
});

video.srcObject=bodyStream;
await video.play();

bodyRunning=true;

poseModel=new Pose({
locateFile:file=>'https://cdn.jsdelivr.net/npm/@mediapipe/pose/'+file
});

poseModel.setOptions({
modelComplexity:1,
smoothLandmarks:true,
enableSegmentation:false,
minDetectionConfidence:0.6,
minTrackingConfidence:0.6
});

poseModel.onResults(results=>{
if(!bodyRunning)return;

if(results.poseLandmarks){
document.getElementById('bodyStatus').textContent='body detected - landmarks visible';
updateLiveCamera('body detected','body landmarks successfully detected');
}else{
document.getElementById('bodyStatus').textContent='body not detected';
updateLiveCamera('body not detected','position yourself in front of the camera');
}
});

bodyCamera=new Camera(video,{
onFrame:async()=>{
if(bodyRunning&&poseModel){
await poseModel.send({image:video});
}
},
width:640,
height:480
});

bodyCamera.start();

openFullCamera('bodyVideo','JARVESH BODY DETECTION AI');

add('jarvesh','body detection camera started');
say('body detection camera started');

}catch(error){
console.error(error);
stopBody();
add('jarvesh','camera could not start check camera permission');
}
}

function stopBody(){
bodyRunning=false;

if(bodyCamera){
bodyCamera.stop();
bodyCamera=null;
}

if(poseModel){
poseModel.close();
poseModel=null;
}

if(bodyStream){
bodyStream.getTracks().forEach(t=>t.stop());
bodyStream=null;
}

let video=document.getElementById('bodyVideo');

if(video.srcObject){
video.srcObject.getTracks().forEach(t=>t.stop());
video.srcObject=null;
}

document.getElementById('bodyPanel').style.display='none';
closeFullCamera();
}

// HAND GESTURE AI
let handCamera=null;
let handModel=null;
let handRunning=false;
let handMode='basic';
let lastHandLabel='';
let lastHandTime=0;
let signText='';
let handStream=null;

function updateSignOutput(){
document.getElementById('signOutput').textContent=
signText||'No gesture detected yet';
}

async function startHand(mode){
if(handRunning)stopHand();

handMode=mode;
lastHandLabel='';
lastHandTime=0;

document.getElementById('handPanel').style.display='block';
document.getElementById('handStatus').textContent='loading ai model';

try{
const video=document.getElementById('handVideo');

handStream=await navigator.mediaDevices.getUserMedia({
video:{facingMode:'user'},audio:false
});

video.srcObject=handStream;
await video.play();

const mp=await import(
'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/vision_bundle.mjs'
);

const vision=await mp.FilesetResolver.forVisionTasks(
'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm'
);

handModel=await mp.GestureRecognizer.createFromOptions(vision,{
baseOptions:{
modelAssetPath:'https://storage.googleapis.com/mediapipe-tasks/gesture_recognizer/gesture_recognizer.task'
},
runningMode:'VIDEO',
numHands:1
});

handRunning=true;

handCamera=new Camera(video,{
onFrame:async()=>{
if(handRunning&&handModel&&video.readyState>=2){
try{
const result=handModel.recognizeForVideo(video,performance.now());
onHandResults(result);
}catch(error){
console.error('gesture recognition error:',error);
}
}
},
width:640,
height:480
});

handCamera.start();

openFullCamera('handVideo','JARVESH AI GESTURE RECOGNIZER');

updateLiveCamera('waiting for hand','bring your hand in front of the camera');

document.getElementById('handStatus').textContent='pretrained ai gesture model on';
add('jarvesh','ai hand gesture camera started');

}catch(error){
console.error(error);
stopHand();
add('jarvesh','ai model could not load check internet and camera permission');
}
}

function onHandResults(result){
if(!handRunning)return;

const gesture=result.gestures?.[0]?.[0];

if(!gesture||gesture.categoryName==='None'||gesture.score<0.55){
document.getElementById('handStatus').textContent='no clear gesture detected';
updateLiveCamera('gesture not detected','show your hand clearly');
lastHandLabel='';
return;
}

const names={
'Open_Palm':'open palm',
'Closed_Fist':'closed fist',
'Pointing_Up':'pointing up',
'Thumb_Up':'thumbs up',
'Thumb_Down':'thumbs down',
'Victory':'victory peace',
'ILoveYou':'i love you'
};

const label=cleanText(names[gesture.categoryName]||gesture.categoryName);

document.getElementById('handStatus').textContent=
'detected: '+label+' ('+Math.round(gesture.score*100)+'%)';

updateLiveCamera('detected: '+label,'ai confidence: '+Math.round(gesture.score*100)+'%');

const now=Date.now();

if(label===lastHandLabel&&now-lastHandTime<1800)return;
if(now-lastHandTime<1000)return;

lastHandLabel=label;
lastHandTime=now;

if(handMode==='basic'){
const message='your hand gesture: '+label;
document.getElementById('signOutput').textContent=cleanText(message);
add('jarvesh',message);
say(message);
}else{
signText+=(label+' ').toLowerCase();
updateSignOutput();
add('jarvesh','recognized gesture: '+label);
}
}

function stopHand(){
handRunning=false;

if(handCamera){
handCamera.stop();
handCamera=null;
}

if(handModel){
handModel.close();
handModel=null;
}

if(handStream){
handStream.getTracks().forEach(t=>t.stop());
handStream=null;
}

const video=document.getElementById('handVideo');

if(video.srcObject){
video.srcObject.getTracks().forEach(t=>t.stop());
video.srcObject=null;
}

document.getElementById('handPanel').style.display='none';
document.getElementById('handStatus').textContent='camera stopped';
closeFullCamera();
}

// SIGN TEXT CONTROLS
function addSignSpace(){
signText+=' ';
updateSignOutput();
}

function deleteSignLetter(){
signText=signText.slice(0,-1);
updateSignOutput();
}

function clearSignText(){
signText='';
updateSignOutput();
}

function speakSignText(){
if(signText.trim())say(signText);
else say('there is no text yet');
}


// PLANT DOCTOR - CAMERA + PHOTO SCAN
let plantCameraStream=null;
let plantScanFile=null;
async function startPlantCamera(){
  try{
    stopPlantCamera();
    plantCameraStream=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:"environment"}},audio:false});
    const video=document.getElementById("plantCameraVideo");video.srcObject=plantCameraStream;video.style.display="block";
    document.getElementById("plantReport").textContent="Camera ready. Plant ko frame mein rakhein, phir CAPTURE & SCAN dabayein.";
    say("Plant camera ready. Place the plant in view and press capture and scan.");
  }catch(e){document.getElementById("plantReport").textContent="Camera open nahi hua. Browser camera permission allow karein aur HTTPS par kholein.";say("Camera could not start. Please allow camera permission.");}
}
function stopPlantCamera(){if(plantCameraStream){plantCameraStream.getTracks().forEach(t=>t.stop());plantCameraStream=null;}const v=document.getElementById("plantCameraVideo");if(v){v.srcObject=null;v.style.display="none";}}
async function capturePlantCamera(){
 const v=document.getElementById("plantCameraVideo");if(!plantCameraStream||!v.videoWidth){document.getElementById("plantReport").textContent="Pehle OPEN CAMERA dabayein.";return;}
 const c=document.getElementById("plantCameraCanvas");c.width=v.videoWidth;c.height=v.videoHeight;c.getContext("2d").drawImage(v,0,0);
 const blob=await new Promise(resolve=>c.toBlob(resolve,"image/jpeg",0.9));if(!blob){say("Photo capture failed.");return;}
 plantScanFile=new File([blob],"plant-camera.jpg",{type:"image/jpeg"});
 const preview=document.getElementById("plantPreview");preview.src=URL.createObjectURL(blob);preview.style.display="block";
 document.getElementById("plantReport").textContent="Photo captured. Starting scan.";stopPlantCamera();await scanPlant();
}
function openPlantDoctor(){
  hideFeaturePanels();
  document.getElementById('plantPanel').style.display='block';
  document.getElementById('plantReport').textContent='Choose a plant image and press SCAN PLANT.';
  add('jarvesh','Plant Doctor ready. Upload or take a plant photo, then press Scan Plant.');
}
function closePlantDoctor(){
  stopPlantCamera();
  document.getElementById('plantPanel').style.display='none';
}
function previewPlantImage(){
  const file=document.getElementById('plantFile').files[0];
  plantScanFile=file||null;
  const preview=document.getElementById('plantPreview');
  const marked=document.getElementById('plantMarked');
  if(!file){preview.style.display='none';return;}
  if(!file.type.startsWith('image/')){document.getElementById('plantReport').textContent='Please select an image file.';return;}
  preview.src=URL.createObjectURL(file);
  preview.style.display='block';
  marked.style.display='none';
  document.getElementById('plantReport').textContent='Photo selected. Press SCAN PLANT.';
}
async function scanPlant(){
  const file=plantScanFile||document.getElementById('plantFile').files[0];
  const report=document.getElementById('plantReport');
  const marked=document.getElementById('plantMarked');
  if(!file){report.textContent='Please upload or take a plant photo first.';return;}
  report.textContent='Scanning image... please wait.';
  marked.style.display='none';
  try{
    const formData=new FormData();
    formData.append('file',file);
    const response=await fetch('/api/plant-scan',{method:'POST',body:formData});
    const data=await response.json();
    if(!response.ok)throw new Error(data.detail||'Plant scan failed');
    report.textContent=data.report||'Scan completed, but no report was returned.';
    if(data.image){
      marked.src='data:image/jpeg;base64,'+data.image;
      marked.style.display='block';
    }else if(data.marked_image){
      marked.src=data.marked_image;
      marked.style.display='block';
    }
    add('jarvesh','Plant scan completed. Review the visual observations and care suggestions.');
    say(report.textContent);
  }catch(error){
    console.error(error);
    report.textContent='Plant scan could not be completed: backend /api/plant-scan unavailable or server error. Backend must be running.';
    say('Plant scan failed. The backend server is not responding.');
  }
}
function speakPlantReport(){
  const report=document.getElementById('plantReport').textContent.trim();
  if(report&&report!=='Choose a plant image and press SCAN PLANT.')say(report);
  else say('Please scan a plant image first.');
}

// SMART MEMORY - stored locally in this browser
function saveJarveshMemory(){
 const field=document.getElementById('memoryInput');
 const value=String(field.value||'').trim();
 const result=document.getElementById('memoryResult');
 if(!value){result.textContent='Please type something to save first.';return;}
 const items=JSON.parse(localStorage.getItem('jmemory')||'[]');
 items.push(value);
 localStorage.setItem('jmemory',JSON.stringify(items));
 field.value='';
 result.textContent='Saved: '+value;
}
function showJarveshMemory(){
 const items=JSON.parse(localStorage.getItem('jmemory')||'[]');
 document.getElementById('memoryResult').textContent=items.length?items.map((v,i)=>(i+1)+'. '+v).join('\n'):'No saved memories yet.';
}
function clearJarveshMemory(){
 if(!confirm('Clear all saved JARVESH memories from this browser?'))return;
 localStorage.removeItem('jmemory');
 document.getElementById('memoryResult').textContent='All saved memories cleared.';
}

// NEW FEATURES - COMMAND ACTIVATED ONLY
function hideFeaturePanels(){
['objectPanel','imagePanel','studyPanel','avatarPanel','plantPanel','memoryPanel','roomPanel'].forEach(id=>{
document.getElementById(id).style.display='none';
});
}

function showFeaturePanel(id){
hideFeaturePanels();
document.getElementById(id).style.display='block';
}

let objectStream=null;
let objectModel=null;
let objectRunning=false;
let objectFrame=null;

async function startObjectDetection(){
if(objectRunning)return;
showFeaturePanel('objectPanel');
const video=document.getElementById('objectVideo');
const status=document.getElementById('objectStatus');
status.textContent='Loading AI model and camera...';

try{
if(!window.cocoSsd)throw new Error('Object detection library did not load');

objectStream=await navigator.mediaDevices.getUserMedia({video:true,audio:false});
video.srcObject=objectStream;
await video.play();

objectModel=await cocoSsd.load();
objectRunning=true;
status.textContent='AI object detection is running.';
add('jarvesh','object detection started');
detectObjectsLoop();

}catch(error){
console.error(error);
stopObjectDetection();
status.textContent='Could not start. Check internet and camera permission.';
add('jarvesh','object detection could not start. Check camera permission and internet.');
}
}

async function detectObjectsLoop(){
if(!objectRunning||!objectModel)return;

const video=document.getElementById('objectVideo');
const canvas=document.getElementById('objectCanvas');

if(video.readyState>=2){
try{
const predictions=await objectModel.detect(video);
const ctx=canvas.getContext('2d');

canvas.width=video.videoWidth;
canvas.height=video.videoHeight;

ctx.clearRect(0,0,canvas.width,canvas.height);
ctx.drawImage(video,0,0,canvas.width,canvas.height);

const found=[];

predictions.forEach(item=>{
if(item.score<0.55)return;

ctx.strokeStyle='#36b7ff';
ctx.lineWidth=3;
ctx.strokeRect(...item.bbox);

ctx.fillStyle='#36b7ff';
ctx.font='16px Arial';
ctx.fillText(item.class+' '+Math.round(item.score*100)+'%',item.bbox[0],Math.max(18,item.bbox[1]-5));

found.push(item.class+' ('+Math.round(item.score*100)+'%)');
});

document.getElementById('objectResult').textContent=
found.length?'Detected: '+[...new Set(found)].join(', '):'No clear object detected.';

}catch(error){
console.error(error);
}
}

if(objectRunning)objectFrame=requestAnimationFrame(detectObjectsLoop);
}

function stopObjectDetection(){
objectRunning=false;

if(objectFrame)cancelAnimationFrame(objectFrame);

if(objectStream){
objectStream.getTracks().forEach(track=>track.stop());
objectStream=null;
}

const video=document.getElementById('objectVideo');
if(video)video.srcObject=null;

objectModel=null;

const panel=document.getElementById('objectPanel');
if(panel)panel.style.display='none';

const status=document.getElementById('objectStatus');
if(status)status.textContent='Object detection is off.';
}

async function readUploadedImage(){
const file=document.getElementById('readerFile').files[0];
const output=document.getElementById('readerResult');

if(!file){
output.textContent='Please select an image first.';
return;
}

if(!window.Tesseract){
output.textContent='Text reader library did not load. Check internet.';
return;
}

output.textContent='Reading image... please wait.';

try{
const result=await Tesseract.recognize(file,'eng');
const text=result.data.text.trim();

output.textContent=text||'No readable text found in this image.';

if(text)add('jarvesh','Image text: '+text);

}catch(error){
console.error(error);
output.textContent='Could not read this image. Try a clearer photo.';
}
}

async function askStudyMode(){
const question=document.getElementById('studyQuestion').value.trim();

if(!question){
add('jarvesh','Please type a question for Study Mode.');
return;
}

document.getElementById('studyQuestion').value='';
hideFeaturePanels();

await run('study mode: '+question);
}

function openSmartSearch(query){
const q=String(query||'').trim();

if(!q){
add('jarvesh','Tell me what you want to search. Example: search photosynthesis');
return;
}

window.open('https://www.google.com/search?q='+encodeURIComponent(q),'_blank','noopener');
add('jarvesh','Opening web search for: '+q);
}

// COLOUR DETECTOR - CHOOSE A PRESET OR ANY CUSTOM COLOUR
const colourValues={
red:'#ff0000',orange:'#ff8800',yellow:'#ffff00',lime:'#aaff00',
green:'#00cc44',cyan:'#00ffff',blue:'#0066ff',navy:'#000080',
purple:'#8000ff',magenta:'#ff00ff',pink:'#ff69b4',brown:'#8b4513',
white:'#ffffff',grey:'#808080',black:'#000000'
};
let selectedColourName='red';
let selectedColourHex='#ff0000';
let colorStream=null;
let colorRunning=false;
let colorFrame=null;
let colorAudio=null;
let sirenTimer=null;
let sirenOn=false;
let lastColorAlert=0;

function openColorPicker(){
  hideFeaturePanels();
  document.getElementById('colorSelectPanel').style.display='block';
  applyColorPreset();
  add('jarvesh','choose a colour and press start fullscreen camera');
}
function closeColorPicker(){
  document.getElementById('colorSelectPanel').style.display='none';
}
function applyColorPreset(){
  const preset=document.getElementById('colorPreset').value;
  if(preset==='custom'){
    chooseCustomColor();
    return;
  }
  selectedColourName=preset;
  selectedColourHex=colourValues[preset]||'#ff0000';
  document.getElementById('customColor').value=selectedColourHex;
}
function chooseCustomColor(){
  selectedColourHex=document.getElementById('customColor').value.toLowerCase();
  selectedColourName='custom';
  document.getElementById('colorPreset').value='custom';
}
function hexToRgb(hex){
  const value=hex.replace('#','');
  return {r:parseInt(value.slice(0,2),16),g:parseInt(value.slice(2,4),16),b:parseInt(value.slice(4,6),16)};
}
function rgbToHsv(r,g,b){
  r/=255;g/=255;b/=255;
  const max=Math.max(r,g,b),min=Math.min(r,g,b),d=max-min;
  let h=0,s=max===0?0:d/max,v=max;
  if(d!==0){
    if(max===r)h=((g-b)/d)%6;
    else if(max===g)h=(b-r)/d+2;
    else h=(r-g)/d+4;
    h*=60;if(h<0)h+=360;
  }
  return {h,s:s*100,v:v*100};
}
function startSiren(){
  if(sirenOn)return;
  sirenOn=true;
  try{
    const AC=window.AudioContext||window.webkitAudioContext;
    if(!AC)return;
    colorAudio=new AC();
    if(colorAudio.state==='suspended')colorAudio.resume();
    let high=false;
    sirenTimer=setInterval(()=>{
      if(!colorAudio||colorAudio.state==='closed')return;
      const osc=colorAudio.createOscillator();
      const gain=colorAudio.createGain();
      osc.type='sine';
      osc.frequency.value=high?1050:720;
      gain.gain.setValueAtTime(0.0001,colorAudio.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.12,colorAudio.currentTime+0.025);
      gain.gain.setValueAtTime(0.12,colorAudio.currentTime+0.13);
      gain.gain.exponentialRampToValueAtTime(0.0001,colorAudio.currentTime+0.2);
      osc.connect(gain);gain.connect(colorAudio.destination);
      osc.start();osc.stop(colorAudio.currentTime+0.21);
      high=!high;
    },240);
  }catch(e){console.warn('Siren audio unavailable',e);}
}
function stopSiren(){
  sirenOn=false;
  if(sirenTimer){clearInterval(sirenTimer);sirenTimer=null;}
  if(colorAudio){
    colorAudio.close().catch(()=>{});
    colorAudio=null;
  }
}
function colorMatches(r,g,b,target){
  const t=rgbToHsv(target.r,target.g,target.b);
  const p=rgbToHsv(r,g,b);
  const name=selectedColourName;
  if(name==='white')return p.v>78&&p.s<25;
  if(name==='black')return p.v<23;
  if(name==='grey')return p.v>=23&&p.v<=72&&p.s<22;
  if(name==='brown')return p.h>=8&&p.h<=42&&p.s>28&&p.v<62;
  let dh=Math.abs(p.h-t.h);dh=Math.min(dh,360-dh);
  const hueTolerance=(name==='custom'?17:22);
  return dh<=hueTolerance&&p.s>=Math.max(22,t.s*0.35)&&p.v>=Math.max(18,t.v*0.25);
}
async function startColorDetection(){
  if(colorRunning)return;
  const video=document.getElementById('colorVideo');
  const overlay=document.getElementById('colorFullscreen');
  closeColorPicker();
  document.getElementById('colorSelectedLabel').textContent='Selected colour: '+selectedColourName+' ('+selectedColourHex+')';
  document.getElementById('colorSwatch').style.background=selectedColourHex;
  document.getElementById('colorStatus').textContent='Requesting camera...';
  overlay.classList.add('active');
  try{
    colorStream=await navigator.mediaDevices.getUserMedia({video:{facingMode:'environment'},audio:false});
    video.srcObject=colorStream;
    await video.play();
    colorRunning=true;
    document.getElementById('colorStatus').textContent='Scanning for '+selectedColourName+'...';
    add('jarvesh','fullscreen colour detector started for '+selectedColourName);
    detectChosenColour();
  }catch(error){
    console.error(error);
    stopColorDetection();
    add('jarvesh','could not start colour camera. allow camera permission and try again');
  }
}
function detectChosenColour(){
  if(!colorRunning)return;
  const video=document.getElementById('colorVideo');
  const canvas=document.getElementById('colorCanvas');
  if(video.readyState>=2&&video.videoWidth){
    const ctx=canvas.getContext('2d',{willReadFrequently:true});
    const w=320,h=Math.max(180,Math.round(320*video.videoHeight/video.videoWidth));
    canvas.width=w;canvas.height=h;
    const sample=document.createElement('canvas');
    sample.width=w;sample.height=h;
    const sctx=sample.getContext('2d',{willReadFrequently:true});
    sctx.drawImage(video,0,0,w,h);
    const image=sctx.getImageData(0,0,w,h);
    const target=hexToRgb(selectedColourHex);
    let minX=w,minY=h,maxX=-1,maxY=-1,count=0;
    // Sample every second pixel for responsive detection on ordinary laptops.
    for(let y=0;y<h;y+=2){
      for(let x=0;x<w;x+=2){
        const i=(y*w+x)*4;
        if(colorMatches(image.data[i],image.data[i+1],image.data[i+2],target)){
          minX=Math.min(minX,x);minY=Math.min(minY,y);
          maxX=Math.max(maxX,x);maxY=Math.max(maxY,y);
          count++;
        }
      }
    }
    ctx.clearRect(0,0,w,h);
    const enough=count>Math.max(35,(w*h)*0.00035);
    if(enough&&maxX>minX&&maxY>minY){
      ctx.strokeStyle='#39ff88';ctx.lineWidth=4;
      ctx.strokeRect(minX,minY,maxX-minX,maxY-minY);
      ctx.fillStyle='#39ff88';ctx.font='bold 13px Arial';
      ctx.fillText(selectedColourName.toUpperCase(),minX,Math.max(15,minY-6));
      const rgb=hexToRgb(selectedColourHex);
      document.getElementById('colorReadout').textContent=
        selectedColourName+' | '+selectedColourHex.toUpperCase()+' | RGB '+rgb.r+', '+rgb.g+', '+rgb.b;
      document.getElementById('colorStatus').textContent='COLOUR DETECTED - BOX HIGHLIGHTED';
      startSiren();
      const now=Date.now();
      if(now-lastColorAlert>3500){
        add('jarvesh',selectedColourName+' colour detected. siren alert active.');
        lastColorAlert=now;
      }
    }else{
      document.getElementById('colorReadout').textContent='Waiting for '+selectedColourName+'...';
      document.getElementById('colorStatus').textContent='Selected colour not found';
      stopSiren();
    }
  }
  if(colorRunning)colorFrame=requestAnimationFrame(detectChosenColour);
}
function stopColorDetection(){
  colorRunning=false;
  if(colorFrame)cancelAnimationFrame(colorFrame);
  stopSiren();
  if(colorStream){colorStream.getTracks().forEach(track=>track.stop());colorStream=null;}
  const video=document.getElementById('colorVideo');
  if(video){video.pause();video.srcObject=null;}
  document.getElementById('colorFullscreen').classList.remove('active');
  document.getElementById('colorSelectPanel').style.display='none';
  document.getElementById('colorStatus').textContent='Colour detector stopped';
  add('jarvesh','colour detector and siren stopped');
}

// ============================================================
// CHAT ROOM + VOICE / VIDEO CALL
// Free: FastAPI WebSocket (chat + signaling) + browser WebRTC with public STUN.
// Maximum 2 users per room (enforced by the backend).
// ============================================================
const ROOM_ICE={iceServers:[
{urls:'stun:stun.l.google.com:19302'},
{urls:'stun:stun1.l.google.com:19302'}
]};

let roomSocket=null;
let roomId='';
let roomUser='';
let roomCount=0;
let roomIsCaller=false;
let roomFullHit=false;
let roomPingTimer=null;

let roomPC=null;
let roomLocalStream=null;
let roomRemoteStream=null;
let roomPendingCandidates=[];
let roomPendingOffer=null;
let roomCallState='idle'; // idle | calling | incoming | active
let roomCallType='voice';

function roomEl(id){return document.getElementById(id);}

function setRoomStatus(text){
 roomEl('roomStatus').textContent=String(text||'');
}

function roomLink(){
 return location.origin+'/?room='+roomId;
}

function getRoomName(){
 const field=roomEl('roomName');
 let name=String(field.value||'').trim().slice(0,30);
 if(!name){
  name='Guest'+Math.floor(100+Math.random()*900);
  field.value=name;
 }
 try{localStorage.setItem('jroomname',name);}catch(e){}
 return name;
}

function openRoomPanel(){
 showFeaturePanel('roomPanel');
 const field=roomEl('roomName');
 if(!field.value){
  try{field.value=localStorage.getItem('jroomname')||'';}catch(e){}
 }
 refreshRoomUI();
}

function closeRoomPanel(){
 roomEl('roomPanel').style.display='none';
}

function refreshRoomUI(){
 const connected=!!roomSocket&&roomSocket.readyState<=1;
 roomEl('roomSetup').style.display=connected?'none':'block';
 roomEl('roomActive').style.display=connected?'block':'none';
 if(connected){
  roomEl('roomInfo').textContent='Room ID: '+roomId+' · Users in room: '+roomCount+' / 2';
  roomEl('roomLinkBox').value=roomLink();
 }
 updateCallUI();
}

async function createRoom(){
 if(roomSocket)return;
 setRoomStatus('Creating room...');
 try{
  const response=await fetch('/api/room/create',{method:'POST'});
  if(!response.ok)throw new Error('create failed');
  const data=await response.json();
  await connectRoom(data.room_id);
  add('jarvesh','room created. share the room link with one friend');
 }catch(error){
  console.error(error);
  setRoomStatus('Could not create the room. The backend must be running.');
 }
}

function extractRoomId(value){
 const text=String(value||'').trim();
 const match=text.match(/[?&]room=([A-Za-z0-9]+)/);
 if(match)return match[1];
 if(/^[A-Za-z0-9]{6,32}$/.test(text))return text;
 return '';
}

async function joinRoomFromInput(){
 if(roomSocket)return;
 const id=extractRoomId(roomEl('roomJoinInput').value);
 if(!id){
  setRoomStatus('Please paste a valid room link or room ID.');
  return;
 }
 setRoomStatus('Joining room...');
 try{
  await connectRoom(id);
 }catch(error){
  console.error(error);
  setRoomStatus('Could not join the room. The backend must be running.');
 }
}

async function connectRoom(id){
 const name=getRoomName();

 const check=await fetch('/api/room/'+encodeURIComponent(id));
 if(!check.ok){
  setRoomStatus('Room not found. Check the link or ID.');
  return;
 }

 roomId=id;
 roomUser=name;
 roomCount=0;
 roomFullHit=false;
 roomEl('roomMessages').innerHTML='';

 const protocol=location.protocol==='https:'?'wss:':'ws:';
 const ws=new WebSocket(protocol+'//'+location.host+'/ws/room/'+encodeURIComponent(id));
 roomSocket=ws;

 ws.onopen=()=>{
  setRoomStatus('Connected. Waiting for the other person to join...');
  refreshRoomUI();
  clearInterval(roomPingTimer);
  roomPingTimer=setInterval(()=>{
   if(roomSocket&&roomSocket.readyState===1){
    try{roomSocket.send(JSON.stringify({type:'ping'}));}catch(e){}
   }
  },25000);
 };

 ws.onmessage=event=>handleRoomEvent(event.data);

 ws.onerror=()=>{
  if(roomSocket===ws)setRoomStatus('Connection problem. Please try again.');
 };

 ws.onclose=()=>{
  if(roomSocket!==ws)return;
  const full=roomFullHit;
  roomFullHit=false;
  resetRoomState(full?'This room already has two users. Only 2 users are allowed.':'Disconnected from the room.');
 };

 refreshRoomUI();
}

function handleRoomEvent(raw){
 let data;
 try{data=JSON.parse(raw);}catch(e){return;}
 if(!data||typeof data!=='object')return;

 if(data.type==='history'){
  roomEl('roomMessages').innerHTML='';
  (data.messages||[]).forEach(renderRoomMessage);
 }else if(data.type==='message'){
  renderRoomMessage(data);
 }else if(data.type==='presence'){
  roomCount=Number(data.count)||0;
  roomIsCaller=!!data.caller;
  setRoomStatus(roomCount>=2?'Both users are connected. You can chat or start a call.':'Waiting for the other person. Share the room link.');
  refreshRoomUI();
 }else if(data.type==='room_full'){
  roomFullHit=true;
  setRoomStatus('This room already has two users. Only 2 users are allowed.');
 }else if(data.type==='signal'){
  handleRoomSignal(data.data||{}).catch(error=>console.error('call signal error:',error));
 }
}

function renderRoomMessage(m){
 const box=roomEl('roomMessages');
 const d=document.createElement('div');
 d.className='msg '+(m.username===roomUser?'user':'bot');

 const n=document.createElement('div');
 n.className='who';
 n.textContent=String(m.username||'Guest')+(m.time?' · '+m.time:'');

 const t=document.createElement('div');
 t.textContent=String(m.message||'');

 d.append(n,t);
 box.appendChild(d);
 box.scrollTop=box.scrollHeight;
}

function sendRoomMessage(event){
 if(event)event.preventDefault();
 const field=roomEl('roomMessageInput');
 const text=String(field.value||'').trim();
 if(!text)return false;
 if(!roomSocket||roomSocket.readyState!==1){
  setRoomStatus('Not connected to a room.');
  return false;
 }
 roomSocket.send(JSON.stringify({type:'message',username:roomUser,message:text}));
 field.value='';
 return false;
}

function sendRoomSignal(data){
 if(roomSocket&&roomSocket.readyState===1){
  roomSocket.send(JSON.stringify({type:'signal',data:data}));
 }
}

async function shareRoomLink(){
 if(!roomId)return;
 const url=roomLink();
 if(navigator.share){
  try{
   await navigator.share({title:'JARVESH Chat Room',text:'Join my JARVESH chat room',url:url});
   return;
  }catch(error){
   if(error&&error.name==='AbortError')return;
  }
 }
 copyRoomLink();
}

function copyRoomLink(){
 if(!roomId)return;
 const url=roomLink();
 const fallback=()=>{
  const field=roomEl('roomLinkBox');
  field.focus();
  field.select();
  try{
   document.execCommand('copy');
   setRoomStatus('Room link copied.');
  }catch(e){
   setRoomStatus('Copy the room link manually from the box.');
  }
 };
 if(navigator.clipboard&&window.isSecureContext){
  navigator.clipboard.writeText(url).then(()=>setRoomStatus('Room link copied.')).catch(fallback);
 }else{
  fallback();
 }
}

// ---------- CALLS ----------
async function getRoomMedia(type){
 const wantVideo=type==='video';
 try{
  return await navigator.mediaDevices.getUserMedia({audio:true,video:wantVideo});
 }catch(error){
  if(wantVideo){
   try{
    const audioOnly=await navigator.mediaDevices.getUserMedia({audio:true,video:false});
    setRoomStatus('Camera not available. Continuing with voice only.');
    return audioOnly;
   }catch(e){}
  }
  throw error;
 }
}

function createRoomPC(){
 roomPC=new RTCPeerConnection(ROOM_ICE);
 roomRemoteStream=new MediaStream();

 roomEl('roomRemoteAudio').srcObject=roomRemoteStream;
 roomEl('roomRemoteVideo').srcObject=roomRemoteStream;
 roomEl('roomLocalVideo').srcObject=roomLocalStream;

 roomLocalStream.getTracks().forEach(track=>roomPC.addTrack(track,roomLocalStream));

 roomPC.ontrack=event=>{
  roomRemoteStream.addTrack(event.track);
  roomEl('roomRemoteAudio').play().catch(()=>{});
  roomEl('roomRemoteVideo').play().catch(()=>{});
  updateCallUI();
 };

 roomPC.onicecandidate=event=>{
  if(event.candidate)sendRoomSignal({type:'candidate',candidate:event.candidate});
 };

 roomPC.onconnectionstatechange=()=>{
  if(!roomPC)return;
  const state=roomPC.connectionState;
  if(state==='connected'){
   roomCallState='active';
   setRoomStatus('Call connected.');
   updateCallUI();
  }else if(state==='failed'){
   endRoomCall(true,'Call could not connect. Your network may block direct calls.');
  }
 };
}

async function flushRoomCandidates(){
 const queue=roomPendingCandidates;
 roomPendingCandidates=[];
 for(const candidate of queue){
  try{await roomPC.addIceCandidate(candidate);}catch(e){console.warn('ice candidate skipped',e);}
 }
}

async function startRoomCall(type){
 if(!roomSocket||roomSocket.readyState!==1){
  setRoomStatus('Join a room first.');
  return;
 }
 if(roomCount<2){
  setRoomStatus('Wait until the other person joins the room.');
  return;
 }
 if(roomCallState!=='idle')return;

 roomCallState='calling';
 roomCallType=type==='video'?'video':'voice';
 updateCallUI();

 try{
  roomLocalStream=await getRoomMedia(roomCallType);
 }catch(error){
  console.error(error);
  roomCallState='idle';
  updateCallUI();
  setRoomStatus('Microphone or camera permission is needed for a call.');
  return;
 }

 if(roomCallState!=='calling'){
  roomLocalStream.getTracks().forEach(t=>t.stop());
  roomLocalStream=null;
  return;
 }

 roomCallType=roomLocalStream.getVideoTracks().length?'video':'voice';

 try{
  createRoomPC();
  const offer=await roomPC.createOffer();
  await roomPC.setLocalDescription(offer);
  sendRoomSignal({type:'offer',sdp:offer.sdp,callType:roomCallType});
  setRoomStatus('Calling... waiting for the other person to accept.');
  updateCallUI();
 }catch(error){
  console.error(error);
  endRoomCall(false,'Could not start the call.');
 }
}

async function handleRoomSignal(data){
 const kind=data.type;

 if(kind==='offer'){
  if(roomCallState==='active'||roomCallState==='incoming')return;
  if(roomCallState==='calling'){
   if(roomIsCaller)return;
   endRoomCall(false);
  }
  roomPendingOffer=data;
  roomCallType=data.callType==='video'?'video':'voice';
  roomCallState='incoming';
  updateCallUI();
  setRoomStatus('Incoming '+roomCallType+' call.');
  return;
 }

 if(kind==='answer'){
  if(!roomPC||roomCallState!=='calling')return;
  await roomPC.setRemoteDescription({type:'answer',sdp:data.sdp});
  await flushRoomCandidates();
  roomCallState='active';
  updateCallUI();
  return;
 }

 if(kind==='candidate'||kind==='ice-candidate'){
  const candidate=data.candidate;
  if(!candidate)return;
  if(roomPC&&roomPC.remoteDescription){
   try{await roomPC.addIceCandidate(candidate);}catch(e){console.warn('ice candidate skipped',e);}
  }else{
   roomPendingCandidates.push(candidate);
  }
  return;
 }

 if(kind==='end'){
  if(roomCallState!=='idle')endRoomCall(false,'The other person ended the call.');
 }
}

async function acceptRoomCall(){
 if(roomCallState!=='incoming'||!roomPendingOffer)return;
 const offer=roomPendingOffer;
 roomPendingOffer=null;

 try{
  roomLocalStream=await getRoomMedia(roomCallType);
 }catch(error){
  console.error(error);
  endRoomCall(true,'Microphone or camera permission is needed to answer the call.');
  return;
 }

 if(roomCallState!=='incoming'){
  roomLocalStream.getTracks().forEach(t=>t.stop());
  roomLocalStream=null;
  return;
 }

 roomCallType=roomLocalStream.getVideoTracks().length?roomCallType:'voice';

 try{
  createRoomPC();
  await roomPC.setRemoteDescription({type:'offer',sdp:offer.sdp});
  await flushRoomCandidates();
  const answer=await roomPC.createAnswer();
  await roomPC.setLocalDescription(answer);
  sendRoomSignal({type:'answer',sdp:answer.sdp});
  roomCallState='active';
  setRoomStatus('Connecting call...');
  updateCallUI();
 }catch(error){
  console.error(error);
  endRoomCall(true,'Could not answer the call.');
 }
}

function declineRoomCall(){
 endRoomCall(true,'Call declined.');
}

function endRoomCall(notify,message){
 if(notify&&roomCallState!=='idle')sendRoomSignal({type:'end'});

 if(roomPC){
  roomPC.onicecandidate=null;
  roomPC.ontrack=null;
  roomPC.onconnectionstatechange=null;
  try{roomPC.close();}catch(e){}
  roomPC=null;
 }

 if(roomLocalStream){
  roomLocalStream.getTracks().forEach(t=>t.stop());
  roomLocalStream=null;
 }

 roomRemoteStream=null;
 ['roomRemoteAudio','roomRemoteVideo','roomLocalVideo'].forEach(id=>{
  const el=roomEl(id);
  if(el)el.srcObject=null;
 });

 roomPendingCandidates=[];
 roomPendingOffer=null;
 roomCallState='idle';
 updateCallUI();
 if(message)setRoomStatus(message);
}

function toggleRoomMute(){
 if(!roomLocalStream)return;
 const tracks=roomLocalStream.getAudioTracks();
 if(!tracks.length)return;
 const enable=!tracks[0].enabled;
 tracks.forEach(t=>{t.enabled=enable;});
 roomEl('roomMuteBtn').textContent=enable?'MUTE':'UNMUTE';
}

function toggleRoomCamera(){
 if(!roomLocalStream)return;
 const tracks=roomLocalStream.getVideoTracks();
 if(!tracks.length)return;
 const enable=!tracks[0].enabled;
 tracks.forEach(t=>{t.enabled=enable;});
 roomEl('roomCamBtn').textContent=enable?'CAMERA OFF':'CAMERA ON';
}

function updateCallUI(){
 const idle=roomCallState==='idle';
 const inCall=roomCallState==='calling'||roomCallState==='active';
 const connected=!!roomSocket&&roomSocket.readyState===1;
 const hasVideo=!!roomLocalStream&&roomLocalStream.getVideoTracks().length>0;

 roomEl('roomVoiceBtn').disabled=!(idle&&connected&&roomCount>=2);
 roomEl('roomVideoBtn').disabled=!(idle&&connected&&roomCount>=2);
 roomEl('roomMuteBtn').disabled=!inCall;
 roomEl('roomCamBtn').disabled=!(inCall&&hasVideo);
 roomEl('roomEndBtn').disabled=!inCall;

 roomEl('roomIncoming').style.display=roomCallState==='incoming'?'block':'none';
 roomEl('roomIncomingText').textContent='Incoming '+roomCallType+' call from the other user';

 roomEl('roomCallVideos').classList.toggle('active',inCall&&roomCallType==='video'&&hasVideo);

 if(!inCall){
  roomEl('roomMuteBtn').textContent='MUTE';
  roomEl('roomCamBtn').textContent='CAMERA OFF';
 }
}

function resetRoomState(message){
 endRoomCall(false);
 clearInterval(roomPingTimer);
 roomPingTimer=null;
 roomSocket=null;
 roomId='';
 roomCount=0;
 refreshRoomUI();
 setRoomStatus(message);
}

function leaveRoom(){
 if(!roomSocket){
  setRoomStatus('You are not in a room.');
  return;
 }
 endRoomCall(true);
 const ws=roomSocket;
 roomSocket=null;
 try{ws.close();}catch(e){}
 resetRoomState('You left the room.');
 try{history.replaceState(null,'',location.pathname);}catch(e){}
}

window.addEventListener('beforeunload',()=>{
 if(roomSocket){
  try{roomSocket.close();}catch(e){}
 }
});

// COMMAND SYSTEM
async function run(c){
c=cleanText(c);
if(!c)return;

add('you',c);

if(['chat room','open chat room','create room','join room','live chat','room chat'].includes(c)){
openRoomPanel();
add('jarvesh','chat room is ready. create a room or join with a link. maximum 2 users per room.');
return;
}

if(['leave room','stop chat room','close chat room'].includes(c)){
leaveRoom();
add('jarvesh','you left the chat room');
return;
}

if(['colour detect','color detect','colour detector','color detector','start colour detection','start color detection'].includes(c)){
openColorPicker();
return;
}
if(['stop colour detection','stop color detection','stop colour ai','stop color ai'].includes(c)){
stopColorDetection();
return;
}

if(['plant doctor','plant scan','scan plant','plant health','plant scanner'].includes(c)){
 openPlantDoctor();
 return;
}

if(['object detection','start object detection','object ai'].includes(c)){
await startObjectDetection();
return;
}

if(['stop object detection','stop object ai'].includes(c)){
stopObjectDetection();
add('jarvesh','object detection stopped');
return;
}

if(['image reader','read image','image text reader'].includes(c)){
showFeaturePanel('imagePanel');
add('jarvesh','image reader is ready. Upload a photo and press read image.');
return;
}

if(['study mode','open study mode'].includes(c)){
showFeaturePanel('studyPanel');
add('jarvesh','study mode is ready. Type your question in the study panel.');
return;
}

if(['avatar','3d avatar','show avatar','open avatar'].includes(c)){
showFeaturePanel('avatarPanel');
add('jarvesh','your assistant avatar is ready.');
return;
}

if(c.startsWith('search ')){
openSmartSearch(c.slice(7));
return;
}

if(['body language','body','body detection'].includes(c)){
say('starting body detection');
await startBody();
return;
}

if(['stop body','stop body language','camera band'].includes(c)){
stopBody();
add('jarvesh','body camera stopped');
say('camera stopped');
return;
}

if(['hand gesture','basic gesture'].includes(c)){
await startHand('basic');
return;
}

if(['sign language','sign to text'].includes(c)){
await startHand('sign');
return;
}

if(['stop hand','stop hand gesture','stop sign'].includes(c)){
stopHand();
add('jarvesh','hand ai camera stopped');
say('hand camera stopped');
return;
}

try{
let r=await fetch('/api/command',{
method:'POST',
headers:{'Content-Type':'application/json'},
body:JSON.stringify({command:c})
});

if(!r.ok)throw new Error('server error');

let data=await r.json();
let x=data.reply;

if(typeof x!=='string'){
x='the server returned an invalid response';
}

if(x.startsWith('OPEN_URL:')){
window.open(x.slice(9),'_blank','noopener');
x='opening the website in your browser';
}

else if(x.startsWith('SAVE_MEMORY:')){
let a=JSON.parse(localStorage.getItem('jmemory')||'[]');
a.push(cleanText(x.slice(12)));
localStorage.setItem('jmemory',JSON.stringify(a));
x='saved this information in this browser';
}

else if(x==='GET_MEMORY'){
let a=JSON.parse(localStorage.getItem('jmemory')||'[]');
x=a.length?'your saved information: '+a.join(' | '):'no saved information yet';
}

else if(x.startsWith('SET_ALARM:')){
let m=Number(x.split(':')[1]);

if(Number.isFinite(m)&&m>0){
x='your alarm is set for '+m+' minutes keep this page open';

setTimeout(()=>{
add('jarvesh','your alarm is ringing');
say('your alarm is ringing');
},m*60000);

}else{
x='invalid alarm time';
}
}

else if(x==='CLEAR_CHAT'){
chat.innerHTML='';
x='chat cleared';
}

x=cleanText(x);
add('jarvesh',x);
say(x);

}catch(error){
console.error(error);
add('jarvesh','could not connect to the server please try again');
}
}

// SEND MESSAGE
document.getElementById('form').onsubmit=e=>{
e.preventDefault();

let c=cleanText(input.value);

if(c){
input.value='';
run(c);
}
};

// HINDI TO ENGLISH TRANSLATION
async function translateToEnglish(text){
text=String(text).trim();

const hasHindi=/[\u0900-\u097F]/.test(text);

if(!hasHindi){
return cleanText(text);
}

const url='https://api.mymemory.translated.net/get?q='+
encodeURIComponent(text)+'&langpair=hi|en';

const response=await fetch(url);

if(!response.ok){
throw new Error('translation service unavailable');
}

const data=await response.json();
const translated=data?.responseData?.translatedText;

if(!translated){
throw new Error('translation failed');
}

return cleanText(translated);
}

// CONTINUOUS MICROPHONE
const SR=window.SpeechRecognition||window.webkitSpeechRecognition;

function scheduleMicRestart(delay=800){
clearTimeout(restartTimer);

if(!micEnabled||isSpeaking)return;

restartTimer=setTimeout(()=>{
if(micEnabled&&!micBusy&&!isSpeaking){
createRecognition();
}
},delay);
}

function createRecognition(){
if(!SR||!micEnabled||micBusy||isSpeaking)return;

rec=new SR();
rec.lang='hi-IN';
rec.interimResults=false;
rec.maxAlternatives=1;

rec.onstart=()=>{
micBusy=true;
document.getElementById('status').textContent='● LISTENING';
document.getElementById('mic').textContent='STOP MIC';
};

rec.onresult=async e=>{
const spoken=String(e.results[0][0].transcript||'').trim();

if(!spoken)return;

document.getElementById('status').textContent='● TRANSLATING';

try{
const english=cleanText(await translateToEnglish(spoken));

const commandMap={
'open youtube':'open youtube',
'open you tube':'open youtube',
'youtube kholo':'open youtube',
'open google':'open google',
'google kholo':'open google',
'open github':'open github',
'open chatgpt':'open chatgpt',
'open chat gpt':'open chatgpt',
'body language':'body language',
'hand gesture':'hand gesture',
'sign language':'sign language',
'stop body':'stop body',
'stop hand':'stop hand',
'help':'help',
'tell me a joke':'joke',
'clear chat':'clear chat',
'colour detect':'colour detect',
'color detect':'colour detect',
'colour detector':'colour detect',
'color detector':'colour detect',
'stop colour detection':'stop colour detection',
'stop color detection':'stop colour detection',
'object detection':'object detection',
'start object detection':'object detection',
'stop object detection':'stop object detection',
'image reader':'image reader',
'read image':'image reader',
'study mode':'study mode',
'open study mode':'study mode',
'plant doctor':'plant doctor',
'plant scan':'plant scan',
'scan plant':'plant scan',
'plant health':'plant doctor',
'avatar':'avatar',
'show avatar':'avatar',
'chat room':'chat room',
'open chat room':'chat room',
'create room':'chat room',
'join room':'chat room',
'leave room':'leave room'
};

const finalMessage=cleanText(commandMap[english]||english);

input.value=finalMessage;
document.getElementById('status').textContent='● ONLINE';
document.getElementById('form').requestSubmit();

}catch(error){
console.error('translation error:',error);
document.getElementById('status').textContent='● ONLINE';
add('jarvesh','translation failed check your internet connection and try again');
}
};

rec.onerror=e=>{
console.error('microphone error:',e.error);
document.getElementById('status').textContent='● MIC ERROR';
};

rec.onend=()=>{
micBusy=false;

if(micEnabled&&!isSpeaking){
document.getElementById('status').textContent='● RESTARTING MIC';
scheduleMicRestart(900);
}else if(!micEnabled){
document.getElementById('status').textContent='● ONLINE';
}
};

try{
rec.start();
}catch(error){
micBusy=false;
console.error(error);
scheduleMicRestart(1500);
}
}

async function startMic(){
if(!SR){
add('jarvesh','voice recognition is not supported please use google chrome or microsoft edge');
return;
}

if(micEnabled)return;

micEnabled=true;
document.getElementById('mic').textContent='STOP MIC';

try{
const stream=await navigator.mediaDevices.getUserMedia({audio:true});
stream.getTracks().forEach(track=>track.stop());
createRecognition();

}catch(error){
micEnabled=false;
document.getElementById('mic').textContent='START MIC';
document.getElementById('status').textContent='● MIC PERMISSION NEEDED';
add('jarvesh','please allow microphone permission then click start mic');
}
}

function stopMic(){
micEnabled=false;
clearTimeout(restartTimer);

if(rec){
const old=rec;
rec=null;
try{old.stop();}catch(e){}
}

micBusy=false;
document.getElementById('status').textContent='● ONLINE';
document.getElementById('mic').textContent='START MIC';
}

document.getElementById('mic').onclick=()=>{
if(micEnabled)stopMic();
else startMic();
};

// MICROPHONE STARTS ONLY AFTER THE USER PRESSES START MIC.
// This avoids requesting microphone permission automatically on page load.

// INITIAL SETUP
scrollChat();

// OPEN CHAT ROOM LINKS LIKE /?room=ROOMID
(function(){
const id=new URLSearchParams(location.search).get('room');
if(id&&/^[A-Za-z0-9]{6,32}$/.test(id)){
openRoomPanel();
roomEl('roomJoinInput').value=id;
setRoomStatus('Room link detected. Enter your name and press JOIN ROOM.');
add('jarvesh','room link detected. enter your name and press join room.');
}
})();
</script>
</body>
</html>
