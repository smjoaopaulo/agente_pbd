import type { FileValidation } from './config';

// Gera um ID único para a sessão
export const generateSessionId = (): string => {
  return `session_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
};

// Formata timestamp para exibição
export const formatTimestamp = (): string => {
  const now = new Date();
  return now.toLocaleString('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit'
  });
};

// Parse das fontes de texto para array
export const parseSourcesFromText = (text: string): string[] => {
  if (!text.trim()) return [];
  
  return text
    .split('\n')
    .map(line => line.trim())
    .filter(line => line.length > 0);
};

// Valida arquivo
export const validateFile = (file: File): FileValidation => {
  // Verificar tamanho
  if (file.size > 10 * 1024 * 1024) { // 10MB
    return {
      isValid: false,
      error: `Arquivo "${file.name}" excede o tamanho máximo de 10MB`
    };
  }

  // Verificar tipo de arquivo
  const fileExtension = '.' + file.name.split('.').pop()?.toLowerCase();
  const allowedExtensions = ['.pdf', '.doc', '.docx', '.txt'];
  
  if (!allowedExtensions.includes(fileExtension)) {
    return {
      isValid: false,
      error: `Arquivo "${file.name}" não é um tipo suportado. Tipos aceitos: PDF, DOC, DOCX, TXT`
    };
  }

  return { isValid: true };
};

// Trunca texto para exibição
export const truncateText = (text: string, maxLength: number): string => {
  if (text.length <= maxLength) return text;
  return text.substring(0, maxLength) + '...';
};

// Debounce function
export const debounce = <T extends (...args: any[]) => any>(
  func: T,
  wait: number
): ((...args: Parameters<T>) => void) => {
  let timeout: NodeJS.Timeout;
  return (...args: Parameters<T>) => {
    clearTimeout(timeout);
    timeout = setTimeout(() => func(...args), wait);
  };
};

// Formata tamanho de arquivo
export const formatFileSize = (bytes: number): string => {
  if (bytes === 0) return '0 Bytes';
  
  const k = 1024;
  const sizes = ['Bytes', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  
  return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
};
