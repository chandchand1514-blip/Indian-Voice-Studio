const $ = (id) => document.getElementById(id);
const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
let selectedVoice = "satvik";
const voiceGroups = {
  male: [["satvik","Satvik"],["anirban","Anirban"],["nakul","Nakul"],["vasant","Vasant"],["siddhant","Siddhant"]],
  female: [["charvi","Charvi"],["ahana","Ahana"],["vaidehi","Vaidehi"],["malini","Malini"],["jahnavi","Jahnavi"]]
};
function showVoiceOptions(gender, preferred) {
  const select = $("voiceName");
  select.replaceChildren();
  voiceGroups[gender].forEach(([value,label]) => {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    select.appendChild(option);
  });
  selectedVoice = voiceGroups[gender].some(([value]) => value === preferred)
    ? preferred : voiceGroups[gender][0][0];
  select.value = selectedVoice;
}
showVoiceOptions("male", "satvik");
let audioUrl = "";
let recognition = null;
const overlay = $("menuOverlay");
$("menuOpen").onclick = () => overlay.classList.add("open");
$("menuClose").onclick = () => overlay.classList.remove("open");
overlay.addEventListener("click", e => { if (e.target === overlay) overlay.classList.remove("open"); });
document.querySelectorAll("[data-page]").forEach(button => button.addEventListener("click", () => {
  document.querySelectorAll(".page").forEach(p => p.classList.remove("active"));
  $(button.dataset.page).classList.add("active");
  overlay.classList.remove("open");
}));
$("modeToggle").onclick = () => {
  const night = document.body.classList.toggle("night");
  document.body.classList.toggle("day", !night);
  $("modeToggle").textContent = night ? "Day Mode" : "Night Mode";
};
document.querySelectorAll("[data-voice]").forEach(button => button.onclick = () => {
  const gender = button.dataset.voice;
  document.querySelectorAll("[data-voice]").forEach(b => b.classList.toggle("selected", b === button));
  showVoiceOptions(gender, gender === "male" ? "satvik" : "charvi");
});
$("voiceName").onchange = e => { selectedVoice = e.target.value; };
$("speed").oninput = e => $("speedValue").textContent = Number(e.target.value).toFixed(2) + "×";
$("resetSpeed").onclick = () => { $("speed").value = "1"; $("speedValue").textContent = "1.00×"; };
function createRecognition() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) return null;
  const r = new SpeechRecognition();
  r.lang = "hi-IN"; r.continuous = true; r.interimResults = true;
  r.onresult = event => {
    let finalText = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      if (event.results[i].isFinal) finalText += event.results[i][0].transcript + " ";
    }
    if (finalText) $("speechText").value += finalText;
  };
  r.onerror = event => $("speechStatus").textContent = "Microphone error: " + event.error;
  r.onend = () => { $("micButton").classList.remove("listening"); $("speechStatus").textContent = "Stopped listening."; };
  return r;
}
$("startMic").onclick = () => {
  recognition = createRecognition();
  if (!recognition) { $("speechStatus").textContent = "Speech recognition is not supported in this browser. Try the latest Chrome."; return; }
  try { recognition.start(); $("micButton").classList.add("listening"); $("speechStatus").textContent = "Listening… Speak now."; }
  catch { $("speechStatus").textContent = "Microphone is already active."; }
};
$("micButton").onclick = () => $("startMic").click();
$("stopMic").onclick = () => { if (recognition) recognition.stop(); };
$("generate").onclick = async () => {
  const text = $("ttsText").value.trim();
  if (!text) { $("ttsStatus").textContent = "Please enter some text first."; return; }
  if (!API_BASE) { $("ttsStatus").textContent = "Voice server is not connected yet. The website interface is ready; audio generation will work after backend deployment."; return; }
  $("generate").disabled = true; $("ttsStatus").textContent = "Generating audio…";
  try {
    const response = await fetch(API_BASE + "/api/generate", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({text, lang:$("language").value, voice:selectedVoice, speed:Number($("speed").value)})
    });
    if (!response.ok) throw new Error((await response.text()) || "Audio generation failed");
    const blob = await response.blob();
    if (audioUrl) URL.revokeObjectURL(audioUrl);
    audioUrl = URL.createObjectURL(blob);
    $("audioPlayer").src = audioUrl; $("audioWrap").style.display = "block";
    $("ttsStatus").textContent = "Audio ready.";
  } catch (error) { $("ttsStatus").textContent = "Could not generate audio: " + error.message; }
  finally { $("generate").disabled = false; }
};
$("downloadAudio").onclick = () => {
  if (!audioUrl) return;
  const a = document.createElement("a"); a.href = audioUrl; a.download = "indian-voice-studio.wav"; a.click();
};