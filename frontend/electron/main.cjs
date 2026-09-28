const { app, BrowserWindow, ipcMain } = require('electron')
const path = require('node:path')

const isDev = process.argv.includes('--dev')

// Closing the pet must release RAM: the service stack (backend/wake/sovits) and the
// loaded LLM model keep eating ~9 GB if only the window closes. Fire the backend's
// /api/shutdown (it stops its own supervisor tree + unloads the model) before quitting.
const BACKEND_SHUTDOWN = 'http://127.0.0.1:8000/api/shutdown'

function createWindow() {
  const win = new BrowserWindow({
    width: 392,
    height: 488,
    transparent: true,
    frame: false,
    resizable: false,
    hasShadow: false,
    skipTaskbar: true,
    alwaysOnTop: true,
    focusable: true,
    backgroundColor: '#00000000',
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  })

  win.setAlwaysOnTop(true, 'screen-saver')
  win.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true })
  win.setIgnoreMouseEvents(true, { forward: true })

  if (isDev) {
    win.loadURL('http://127.0.0.1:5173')
  } else {
    win.loadFile(path.join(__dirname, '..', 'dist', 'index.html'))
  }

  ipcMain.on('sapi:quit', () => app.quit())
  ipcMain.on('sapi:set-top', (_e, on) => win.setAlwaysOnTop(!!on, 'screen-saver'))
  ipcMain.on('sapi:set-pass', (_e, pass) => win.setIgnoreMouseEvents(!!pass, { forward: true }))
  ipcMain.on('sapi:move-by', (_e, { dx, dy }) => {
    const [x, y] = win.getPosition()
    win.setPosition(Math.round(x + dx), Math.round(y + dy))
  })
  ipcMain.on('sapi:set-size', (_e, w, h) => {
    if (win.isDestroyed()) return
    const prev = win.isResizable()
    win.setResizable(true)
    win.setSize(Math.max(1, Math.round(w)), Math.max(1, Math.round(h)))
    win.setResizable(prev)
  })

  win.on('closed', () => app.quit())
}

app.whenReady().then(() => {
  createWindow()
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow()
  })
})

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit()
})

app.on('before-quit', () => {
  // Fire-and-forget: the backend tears down its own supervisor trees in a thread.
  if (global.__sofiShutdownSent__) return
  global.__sofiShutdownSent__ = true
  fetch(BACKEND_SHUTDOWN, { method: 'POST' }).catch(() => {})
})