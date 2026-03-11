// Tipos para validação de arquivo
export interface FileValidation {
  isValid: boolean;
  error?: string;
}

// Configurações da aplicação
export const APP_CONFIG = {
  // URLs da API
  API_BASE_URL: import.meta.env.VITE_API_URL || 'http://localhost:8080',
  
  // Configurações de arquivo
  MAX_FILE_SIZE: 10 * 1024 * 1024, // 10MB
  ALLOWED_FILE_TYPES: ['.pdf', '.doc', '.docx', '.txt'],
  
  // Configurações de chat
  MAX_CHAT_HISTORY: 50,
  MAX_CHAT_INPUT_LENGTH: 500,
  
  // Configurações de UI
  ERROR_DISPLAY_TIME: 5000, // 5 segundos
  
  // Configurações de API
  API_TIMEOUT: 30000, // 30 segundos
  API_RETRY_ATTEMPTS: 3,
} as const;

// Tipos de arquivo permitidos
export const ALLOWED_MIME_TYPES = [
  'application/pdf',
  'application/msword',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  'text/plain'
] as const;
