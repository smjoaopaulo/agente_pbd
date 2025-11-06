export interface AvaliacaoRequest {
  session_id: string;
  nome_solucao: string;
  fontes: string[];
}

export interface AvaliacaoResponse {
  resultado: string;
  session_id: string;
  timestamp: string;
  // Adicione outros campos retornados pelo backend, se necessário
}

// ...já existentes...
export interface ChatRequest {
  session_id: string;
  pergunta: string;
}

export interface ChatResponse {
  resposta: string;
  session_id: string;
  timestamp: string;
  historico_resumido?: { role: string; content: string }[];
  fontes?: any[];
}

export interface ApiResponse {
  error?: string;
  [key: string]: any;
}