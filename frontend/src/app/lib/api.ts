import axios from 'axios';

// Accept both supported environment conventions:
//   VITE_API_URL=http://localhost:8000
//   VITE_API_URL=http://localhost:8000/api
// Keeping this normalization here prevents accidental /api/api requests.
const configuredApiUrl = (import.meta.env.VITE_API_URL || 'http://localhost:8000').trim().replace(/\/+$/, '');
const apiBaseUrl = configuredApiUrl.endsWith('/api')
  ? configuredApiUrl
  : `${configuredApiUrl}/api`;

const api = axios.create({
  baseURL: apiBaseUrl,
  headers: { 'Content-Type': 'application/json' },
});

// Attach the current access token to every request.
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token');
  if (token) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${token}`;
  }

  // Do not send the Axios instance's default JSON content type for uploads.
  // The browser must generate multipart/form-data together with its boundary;
  // without that boundary FastAPI reports: "file: Field required".
  if (typeof FormData !== 'undefined' && config.data instanceof FormData) {
    if (config.headers) {
      if (typeof (config.headers as any).delete === 'function') {
        (config.headers as any).delete('Content-Type');
      } else {
        delete config.headers['Content-Type'];
        delete config.headers['content-type'];
      }
    }
  }

  return config;
});

// A 401 from any protected endpoint means the stored access token is no longer
// usable (expired, signed by another backend, or tied to another database).
// Clear it globally instead of leaving the user trapped on a page that keeps
// retrying uploads/recommendations with the same invalid token.
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      if (window.location.pathname !== '/login' && window.location.pathname !== '/register') {
        window.location.href = '/login';
      }
    }
    return Promise.reject(error);
  }
);

export default api;