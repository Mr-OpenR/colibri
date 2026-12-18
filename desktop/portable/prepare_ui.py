"""Adapt the existing desktop wizard to the portable loopback controller."""
from pathlib import Path
import shutil
import sys

def make_ui(src, dest, bridge):
    dest.mkdir(parents=True,exist_ok=True)
    html=(src/"index.html").read_text()
    html=html.replace('<title>Colibri Desktop</title>','<title>Colibri Portable</title><meta name="control-token" content="__CONTROL_TOKEN__">')
    html=html.replace('desktop</div><div class="local">','portable</div><div class="local">')
    html=html.replace('<button id="retry" hidden>Retry</button>','''<button id="retry" hidden>Retry</button>
    <div id="chat-controls" hidden><p>Chat opened in your browser. Keep this tab for starting, stopping and reopening the local service.</p><p><a id="chat-link" target="_blank" rel="noopener" style="color:var(--accent)">Open chat</a></p></div>''')
    html=html.replace('</main>','''<div style="display:flex;justify-content:flex-end;margin:18px 0"><button id="quit">Stop &amp; quit Colibri</button></div><p id="quit-message" role="status" class="sub"></p></main>''')
    html=html.replace('<script src="loader.js">','<script src="bridge.js"></script>\n<script src="loader.js">')
    (dest/"index.html").write_text(html)
    js=(src/"loader.js").read_text()
    js=js.replace('    statusKey = key;\n    show("wizard", wizard);','''    statusKey = key;
    show("chat-controls", key === "chat_ready");
    if (key === "chat_ready") {
      $("chat-link").href = st.chatUrl;
    }
    $("quit").disabled = ["setup_scanning", "setup_installing", "setup_cancelling", "checking", "starting", "loading", "page", "closing"].includes(key);
    show("wizard", wizard);''')
    js=js.replace('const labels = {python:', 'const labels = {chat_ready:"Colibri is ready",closing:"Stopping Colibri…",python:')
    js=js.replace('show("startup-bar", !st.bad);','show("startup-bar", !st.bad && key !== "chat_ready");')
    js=js.replace('  async function poll() {', '''  $("quit").onclick = async () => {
    $("quit").disabled = true;
    try { await invoke("shutdown"); text("quit-message", "Colibri is stopping. You may close this tab."); }
    catch(e) { text("quit-message", String(e)); $("quit").disabled = false; }
  };
  async function poll() {''')
    js=js.replace('if (wizardSeen) report(e); else text("status", String(e));', 'if (statusKey === "closing") { text("status", "Colibri has stopped"); return; } if (wizardSeen) report(e); else text("status", String(e));')
    (dest/"loader.js").write_text(js)
    shutil.copy2(bridge,dest/"bridge.js")

if __name__ == "__main__":
    make_ui(Path(sys.argv[1]),Path(sys.argv[2]),Path(__file__).with_name("bridge.js"))
