import { useState, useCallback } from 'react';
import axios, { AxiosError } from 'axios';
import type { 
  AvaliacaoRequest, 
  AvaliacaoResponse, 
  ChatRequest, 
  ChatResponse,
  ApiResponse 
} from '../types';
import { APP_CONFIG } from '../config';

interface UseApiReturn {
  isLoading: boolean;
  error: string | null;
  clearError: () => void;
  avaliarPrivacidade: (data: AvaliacaoRequest) => Promise<AvaliacaoResponse>;
  enviarMensagemChat: (data: ChatRequest) => Promise<ChatResponse>;
  verificarStatusApi: () => Promise<boolean>;
}

export const useApi = (): UseApiReturn => {
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const clearError = useCallback(() => {
    setError(null);
  }, []);

  const handleError = useCallback((err: unknown): string => {
    console.error('Erro na API:', err);
    
    if (axios.isAxiosError(err)) {
      const axiosError = err as AxiosError<ApiResponse>;
      
      if (axiosError.response) {
        // Erro de resposta do servidor
        const message = axiosError.response.data?.error || axiosError.response.statusText;
        return `Erro do servidor (${axiosError.response.status}): ${message}`;
      } else if (axiosError.request) {
        // Erro de rede
        return 'Erro de conexão. Verifique se o servidor está rodando.';
      }
    }
    
    if (err instanceof Error) {
      return err.message;
    }
    
    return 'Erro desconhecido. Tente novamente.';
  }, []);

  const avaliarPrivacidade = useCallback(async (data: AvaliacaoRequest): Promise<AvaliacaoResponse> => {
    setIsLoading(true);
    setError(null);

    try {
      const response = await axios.post<AvaliacaoResponse>(
        `${APP_CONFIG.API_BASE_URL}/avaliar_privacidade`,
        data,
        {
          timeout: APP_CONFIG.API_TIMEOUT,
          headers: {
            'Content-Type': 'application/json',
          },
        }
      );

      return response.data;
    } catch (err) {
      const errorMessage = handleError(err);
      setError(errorMessage);
      throw new Error(errorMessage);
    } finally {
      setIsLoading(false);
    }
  }, [handleError]);

  const enviarMensagemChat = useCallback(async (data: ChatRequest): Promise<ChatResponse> => {
    try {
      const response = await axios.post<ChatResponse>(
        `${APP_CONFIG.API_BASE_URL}/chat`,
        data,
        {
          timeout: APP_CONFIG.API_TIMEOUT,
          headers: {
            'Content-Type': 'application/json',
          },
        }
      );

      return response.data;
    } catch (err) {
      const errorMessage = handleError(err);
      setError(errorMessage);
      throw new Error(errorMessage);
    }
  }, [handleError]);

  const verificarStatusApi = useCallback(async (): Promise<boolean> => {
    try {
      const response = await axios.get(
        `${APP_CONFIG.API_BASE_URL}/health`,
        {
          timeout: 5000, // 5 segundos para health check
        }
      );
      
      return response.status === 200;
    } catch (err) {
      console.warn('API não disponível:', err);
      return false;
    }
  }, []);

  return {
    isLoading,
    error,
    clearError,
    avaliarPrivacidade,
    enviarMensagemChat,
    verificarStatusApi,
  };
};
