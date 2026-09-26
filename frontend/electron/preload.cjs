const { contextBridge, ipcRenderer } = require('electron')

contextBridge.exposeInMainWorld('sapi', {
  quit: () => ipcRenderer.send('sapi:quit'),
  setTop: (on) => ipcRenderer.send('sapi:set-top', on),
  setPass: (pass) => ipcRenderer.send('sapi:set-pass', pass),
  moveBy: (delta) => ipcRenderer.send('sapi:move-by', delta),
  setSize: (w, h) => ipcRenderer.send('sapi:set-size', w, h),
})