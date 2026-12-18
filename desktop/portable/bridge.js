/* The same setup UI uses a private loopback RPC instead of Tauri IPC. */
window.__TAURI_INTERNALS__ = {
  invoke: async (command, args = {}) => {
    const response = await fetch("/rpc", {
      method:"POST",
      headers:{"Content-Type":"application/json","X-Colibri-Token":document.querySelector('meta[name="control-token"]').content},
      body:JSON.stringify({command,args})
    });
    const data = await response.json();
    if(!response.ok) throw new Error(data.error || "Local request failed.");
    return data.result;
  }
};
