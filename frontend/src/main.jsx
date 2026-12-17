import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './common/styles/variables.css';
import './common/styles/themes.css';
import './common/styles/typography.css';
import './common/styles/global.css';
import './common/styles/shared-ui.css';
import './common/styles/animations.css';
import './common/styles/responsive.css';
import App from './App.jsx';

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>
);
