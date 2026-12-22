import { BrowserRouter } from 'react-router-dom';
import { ThemeProvider } from './context/ThemeContext';
import { AuthProvider } from './context/AuthContext';
import { ScreeningProvider } from './context/ScreeningContext';
import Notification from './common/components/Notification/Notification';
import ThemeBlobCursor from './common/components/BlobCursor/ThemeBlobCursor';
import AppRoutes from './routes/AppRoutes';

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <ScreeningProvider>
          <BrowserRouter>
            <AppRoutes />
            <Notification />
            <ThemeBlobCursor />
          </BrowserRouter>
        </ScreeningProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}
