import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './app/App';
import './styles/globals.css';
import { installClickRipple } from './lib/ripple';
import { installEntranceOnce } from './lib/entranceOnce';
import { installStaleChunkReload } from './lib/staleChunkReload';

installStaleChunkReload();
installClickRipple();
installEntranceOnce();

const rootEl = document.getElementById('root');
if (!rootEl) throw new Error('Root element not found');

createRoot(rootEl).render(
  <StrictMode>
    <App />
  </StrictMode>
);
