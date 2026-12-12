import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import App from './App';
import { AuthProvider } from './providers/AuthProvider';
import { LanguageProvider } from './providers/LanguageProvider';
import { OfflineProvider } from './providers/OfflineProvider';
import { ThemeProvider } from './providers/ThemeProvider';
import './index.css';
import { unstableSetRender } from 'antd';

// React 19 + antd 5 (2026-12-12): antd's STATIC dialogs (Modal.confirm, .info, ...) draw
// through the old React render API, which React 19 removed — so all 22 confirm boxes
// (Auto-Schedule, Publish / Revise from Actions, switching the board to AI, ...) opened
// NOTHING, with only a console warning "antd v5 support React is 16 ~ 18". This is antd's
// own documented bridge (no new package): give it React 19's createRoot.
unstableSetRender((node, container) => {
  const box = container as Element & { _reactRoot?: ReturnType<typeof ReactDOM.createRoot> };
  box._reactRoot ||= ReactDOM.createRoot(container);
  const root = box._reactRoot;
  root.render(node);
  return async () => {
    await new Promise((resolve) => setTimeout(resolve, 0));
    root.unmount();
  };
});

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
      staleTime: 30_000,
    },
  },
});

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <ThemeProvider>
          <LanguageProvider>
            <OfflineProvider>
              <AuthProvider>
                <App />
              </AuthProvider>
            </OfflineProvider>
          </LanguageProvider>
        </ThemeProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>,
);
