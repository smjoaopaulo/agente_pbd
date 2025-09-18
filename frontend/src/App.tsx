'use client';
import React, { useState, useEffect, createContext, useContext } from "react";
import { 
  Search, 
  Moon, 
  Sun, 
  Upload, 
  FileText, 
  Download, 
  Send, 
  Trash2,
  CheckCircle,
  AlertCircle,
  Loader2,
  MessageSquare,
  History,
  Settings,
  Shield,
  Globe
} from "lucide-react";

// =====================
// CONFIGURAÇÕES
// =====================
const APP_CONFIG = {
  API_BASE_URL: "http://localhost:8000",
  ERROR_DISPLAY_TIME: 5000,
  MAX_CHAT_HISTORY: 50,
  FILE_SIZE_LIMIT: 10 * 1024 * 1024, // 10MB
  ALLOWED_FILE_TYPES: ['.pdf', '.doc', '.docx', '.txt']
};

// =====================
// CONTEXT DE TEMA (SEM LOCALSTORAGE)
// =====================
type Theme = 'light' | 'dark';

interface ThemeContextType {
  theme: Theme;
  toggleTheme: () => void;
}

const ThemeContext = createContext<ThemeContextType | undefined>(undefined);

const useTheme = () => {
  const context = useContext(ThemeContext);
  if (context === undefined) {
    throw new Error('useTheme must be used within a ThemeProvider');
  }
  return context;
};

const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [theme, setTheme] = useState<Theme>('light');

  const toggleTheme = () => {
    const newTheme = theme === 'light' ? 'dark' : 'light';
    setTheme(newTheme);
  };

  useEffect(() => {
    document.documentElement.classList.remove('light', 'dark');
    document.documentElement.classList.add(theme);
  }, [theme]);

  return (
    <ThemeContext.Provider value={{ theme, toggleTheme }}>
      <div className={theme}>
        {children}
      </div>
    </ThemeContext.Provider>
  );
};

// =====================
// TIPOS
// =====================
interface ChatMessage {
  autor: string;
  msg: string;
  timestamp: string;
}

interface Avaliacao {
  timestamp: string;
  nome_solucao: string;
  autor: string;
  fontes: string[];
  resultado: string;
  historico_chat: ChatMessage[];
}

// =====================
// HOOK DA API
// =====================
const useApi = () => {
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const clearError = () => setError(null);

  const handleApiCall = async <T,>(
    call: () => Promise<Response>
  ): Promise<T> => {
    try {
      setIsLoading(true);
      const response = await call();
      
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.detail || `Erro ${response.status}: ${response.statusText}`);
      }
      
      return await response.json();
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Erro desconhecido';
      setError(message);
      throw err;
    } finally {
      setIsLoading(false);
    }
  };

  const avaliarPrivacidade = async (data: {
    session_id: string;
    nome_solucao: string;
    fontes: string[];
  }) => {
    return handleApiCall(() =>
      fetch(`${APP_CONFIG.API_BASE_URL}/avaliar_privacidade`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
      })
    );
  };

  const enviarMensagemChat = async (data: {
    session_id: string;
    pergunta: string;
  }) => {
    return handleApiCall(() =>
      fetch(`${APP_CONFIG.API_BASE_URL}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
      })
    );
  };

  const verificarStatusApi = async (): Promise<boolean> => {
    try {
      const response = await fetch(`${APP_CONFIG.API_BASE_URL}/health`);
      return response.ok;
    } catch {
      return false;
    }
  };

  return {
    isLoading,
    error,
    clearError,
    avaliarPrivacidade,
    enviarMensagemChat,
    verificarStatusApi,
  };
};

// =====================
// UTILIDADES
// =====================
const formatTimestamp = (): string => {
  return new Date().toLocaleString('pt-BR');
};

const generateSessionId = (): string => {
  return 'session_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
};

const parseSourcesFromText = (text: string): string[] => {
  return text
    .split('\n')
    .map(line => line.trim())
    .filter(line => line.length > 0);
};

const validateFile = (file: File) => {
  const maxSize = APP_CONFIG.FILE_SIZE_LIMIT;
  const allowedTypes = APP_CONFIG.ALLOWED_FILE_TYPES;
  
  if (file.size > maxSize) {
    return { isValid: false, error: `Arquivo muito grande. Máximo: ${maxSize / 1024 / 1024}MB` };
  }
  
  const extension = '.' + file.name.split('.').pop()?.toLowerCase();
  if (!allowedTypes.includes(extension)) {
    return { isValid: false, error: `Tipo de arquivo não suportado: ${extension}` };
  }
  
  return { isValid: true };
};

const truncateText = (text: string, maxLength: number): string => {
  return text.length > maxLength ? text.substring(0, maxLength) + '...' : text;
};

// =====================
// COMPONENTES REUTILIZÁVEIS
// =====================
const StatusIndicator: React.FC<{ 
  status: boolean; 
  onlineText: string; 
  offlineText: string;
}> = ({ status, onlineText, offlineText }) => (
  <div className={`inline-flex items-center space-x-2 px-4 py-2 rounded-full text-sm font-medium transition-colors ${
    status 
      ? 'bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-300 border border-green-200 dark:border-green-800' 
      : 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-300 border border-red-200 dark:border-red-800'
  }`}>
    <div className={`w-2 h-2 rounded-full ${status ? 'bg-green-500' : 'bg-red-500'} animate-pulse`} />
    <span>{status ? onlineText : offlineText}</span>
  </div>
);

const ThemeToggle: React.FC = () => {
  const { theme, toggleTheme } = useTheme();

  return (
    <button
      onClick={toggleTheme}
      className="p-2 rounded-lg bg-white/10 hover:bg-white/20 dark:bg-gray-800/50 dark:hover:bg-gray-800/70 transition-colors border border-white/20 dark:border-gray-700"
    >
      {theme === 'light' ? (
        <Moon className="h-5 w-5 text-gray-700 dark:text-gray-300" />
      ) : (
        <Sun className="h-5 w-5 text-yellow-500" />
      )}
    </button>
  );
};

const Button: React.FC<{
  children: React.ReactNode;
  onClick?: () => void;
  disabled?: boolean;
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger';
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}> = ({ children, onClick, disabled, variant = 'primary', size = 'md', className = '' }) => {
  const baseClasses = "inline-flex items-center justify-center font-medium transition-colors rounded-lg focus:outline-none focus:ring-2 focus:ring-offset-2";
  
  const variants = {
    primary: "bg-blue-600 hover:bg-blue-700 text-white focus:ring-blue-500 disabled:bg-blue-400",
    secondary: "bg-gray-600 hover:bg-gray-700 text-white focus:ring-gray-500 disabled:bg-gray-400",
    ghost: "bg-transparent hover:bg-gray-100 dark:hover:bg-gray-800 text-gray-700 dark:text-gray-300 focus:ring-gray-500",
    danger: "bg-red-600 hover:bg-red-700 text-white focus:ring-red-500 disabled:bg-red-400"
  };
  
  const sizes = {
    sm: "px-3 py-1.5 text-sm",
    md: "px-4 py-2 text-sm",
    lg: "px-6 py-3 text-base"
  };

  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={`${baseClasses} ${variants[variant]} ${sizes[size]} ${disabled ? 'cursor-not-allowed opacity-50' : ''} ${className}`}
    >
      {children}
    </button>
  );
};

const Card: React.FC<{
  children: React.ReactNode;
  className?: string;
}> = ({ children, className = '' }) => (
  <div className={`bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-xl shadow-lg ${className}`}>
    {children}
  </div>
);

const Input: React.FC<{
  value: string;
  onChange: (e: React.ChangeEvent<HTMLInputElement>) => void;
  placeholder?: string;
  disabled?: boolean;
  type?: string;
  className?: string;
  maxLength?: number;
  onKeyDown?: (e: React.KeyboardEvent<HTMLInputElement>) => void;
}> = ({ value, onChange, placeholder, disabled, type = "text", className = '', maxLength, onKeyDown }) => (
  <input
    type={type}
    value={value}
    onChange={onChange}
    onKeyDown={onKeyDown}
    placeholder={placeholder}
    disabled={disabled}
    maxLength={maxLength}
    className={`w-full px-4 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 focus:ring-2 focus:ring-blue-500 focus:border-blue-500 disabled:bg-gray-50 dark:disabled:bg-gray-700 disabled:cursor-not-allowed ${className}`}
  />
);

const Textarea: React.FC<{
  value: string;
  onChange: (e: React.ChangeEvent<HTMLTextAreaElement>) => void;
  placeholder?: string;
  disabled?: boolean;
  rows?: number;
  className?: string;
}> = ({ value, onChange, placeholder, disabled, rows = 4, className = '' }) => (
  <textarea
    value={value}
    onChange={onChange}
    placeholder={placeholder}
    disabled={disabled}
    rows={rows}
    className={`w-full px-4 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 focus:ring-2 focus:ring-blue-500 focus:border-blue-500 disabled:bg-gray-50 dark:disabled:bg-gray-700 disabled:cursor-not-allowed resize-vertical ${className}`}
  />
);

// =====================
// COMPONENTE PRINCIPAL
// =====================
const AppContent: React.FC = () => {
  // Estados
  const [nomeSolucao, setNomeSolucao] = useState<string>("");
  const [fontesRaw, setFontesRaw] = useState<string>("");
  const [autor, setAutor] = useState<string>("João Paulo Machado");
  const [arquivos, setArquivos] = useState<File[]>([]);
  const [resultado, setResultado] = useState<string | null>(null);
  const [historico, setHistorico] = useState<Avaliacao[]>([]);
  const [chatInput, setChatInput] = useState<string>("");
  const [chat, setChat] = useState<ChatMessage[]>([]);
  const [sessionId] = useState<string>(generateSessionId());
  const [isChatLoading, setIsChatLoading] = useState<boolean>(false);
  const [apiStatus, setApiStatus] = useState<boolean>(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  // Hook da API
  const { 
    isLoading, 
    error, 
    clearError, 
    avaliarPrivacidade, 
    enviarMensagemChat,
    verificarStatusApi 
  } = useApi();

  // Efeitos
  useEffect(() => {
    const checkApiStatus = async () => {
      const status = await verificarStatusApi();
      setApiStatus(status);
    };
    
    checkApiStatus();
    const interval = setInterval(checkApiStatus, 30000);
    return () => clearInterval(interval);
  }, [verificarStatusApi]);

  useEffect(() => {
    if (error) {
      const timer = setTimeout(clearError, APP_CONFIG.ERROR_DISPLAY_TIME);
      return () => clearTimeout(timer);
    }
  }, [error, clearError]);

  // Funções
  const validateForm = (): boolean => {
    const newErrors: Record<string, string> = {};

    if (!nomeSolucao.trim()) {
      newErrors.nomeSolucao = "Nome da solução é obrigatório";
    }

    if (!autor.trim()) {
      newErrors.autor = "Nome do autor é obrigatório";
    }

    if (!fontesRaw.trim()) {
      newErrors.fontes = "Pelo menos uma fonte é obrigatória";
    }

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleFileChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files || []);
    const validFiles: File[] = [];
    const fileErrors: string[] = [];

    for (const file of files) {
      const validation = validateFile(file);
      if (validation.isValid) {
        validFiles.push(file);
      } else if (validation.error) {
        fileErrors.push(validation.error);
      }
    }

    setArquivos(validFiles);

    if (fileErrors.length > 0) {
      setErrors(prev => ({ ...prev, files: fileErrors.join(', ') }));
    } else {
      setErrors(prev => {
        const { files, ...rest } = prev;
        return rest;
      });
    }
  };

  const resetForm = () => {
    setNomeSolucao("");
    setFontesRaw("");
    setArquivos([]);
    setResultado(null);
    setChat([]);
    setChatInput("");
    setErrors({});
    clearError();
  };

  const handleSubmit = async () => {
    if (!validateForm()) return;

    try {
      const fontes = parseSourcesFromText(fontesRaw);

      const response = await avaliarPrivacidade({
        session_id: sessionId,
        nome_solucao: nomeSolucao,
        fontes,
      });

      const typedResponse = response as { resultado: string };
      setResultado(typedResponse.resultado);

      const avaliacao: Avaliacao = {
        timestamp: formatTimestamp(),
        nome_solucao: nomeSolucao,
        autor,
        fontes,
        resultado: (response as { resultado: string }).resultado,
        historico_chat: [],
      };

      setHistorico(prev => [...prev, avaliacao]);
      setChat([]);
      setChatInput("");
    } catch (err) {
      console.error("Erro na avaliação:", err);
    }
  };

  const handleChat = async () => {
    if (!chatInput.trim()) return;
    if (!sessionId) return;

    setIsChatLoading(true);
    const userMessage = chatInput.trim();
    
    const newUserMessage: ChatMessage = {
      autor: "Você",
      msg: userMessage,
      timestamp: formatTimestamp()
    };

    setChat(prev => [...prev, newUserMessage]);
    setChatInput("");

    try {
      const response = await enviarMensagemChat({
        session_id: sessionId,
        pergunta: userMessage,
      });
      
      const resposta = (response as { resposta: string }).resposta;

      const aiMessage: ChatMessage = {
        autor: "IA",
        msg: resposta,
        timestamp: formatTimestamp()
      };

      setChat(prev => {
        const newChat = [...prev, aiMessage];
        return newChat.slice(-APP_CONFIG.MAX_CHAT_HISTORY);
      });
    } catch (err) {
      const errorMessage: ChatMessage = {
        autor: "IA",
        msg: "Desculpe, ocorreu um erro ao processar sua pergunta. Tente novamente.",
        timestamp: formatTimestamp()
      };

      setChat(prev => [...prev, errorMessage]);
    } finally {
      setIsChatLoading(false);
    }
  };

  const handleDownloadPdf = () => {
    try {
      const url = `${APP_CONFIG.API_BASE_URL}/download_pdf?session_id=${sessionId}`;
      window.open(url, '_blank');
    } catch (err) {
      console.error("Erro ao baixar PDF:", err);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 to-indigo-100 dark:from-gray-900 dark:to-gray-800">
      <div className="container mx-auto px-4 py-8 max-w-6xl">
        
        {/* HEADER */}
        <header className="text-center mb-12">
          <div className="flex justify-between items-center mb-8">
            <div className="flex-1" />
            <div className="flex-1 flex justify-center">
              <div className="bg-white dark:bg-gray-800 p-4 rounded-2xl shadow-xl border border-gray-200 dark:border-gray-700">
                <Shield className="h-10 w-10 text-blue-600 dark:text-blue-400" />
              </div>
            </div>
            <div className="flex-1 flex justify-end">
              <ThemeToggle />
            </div>
          </div>
          
          <h1 className="text-6xl font-bold bg-gradient-to-r from-blue-600 to-indigo-600 bg-clip-text text-transparent mb-6">
            Avaliação de Soluções de IA
          </h1>
          <p className="text-xl text-gray-600 dark:text-gray-400 mb-8">
            Privacy by Design & Frameworks de Conformidade
          </p>
          
          <div className="flex justify-center">
            <StatusIndicator 
              status={apiStatus}
              onlineText="API Online"
              offlineText="API Offline"
            />
          </div>
        </header>

        {/* ERRO GLOBAL */}
        {error && (
          <Card className="mb-8 border-red-200 dark:border-red-800 bg-red-50 dark:bg-red-900/20">
            <div className="p-6">
              <div className="flex items-center justify-between">
                <div className="flex items-center">
                  <AlertCircle className="h-6 w-6 text-red-600 dark:text-red-400 mr-3" />
                  <div>
                    <h3 className="font-semibold text-red-800 dark:text-red-300">Erro</h3>
                    <p className="text-red-700 dark:text-red-400">{error}</p>
                  </div>
                </div>
                <Button
                  onClick={clearError}
                  variant="ghost"
                  size="sm"
                >
                  ✕
                </Button>
              </div>
            </div>
          </Card>
        )}

        {/* FORMULÁRIO */}
        <Card className="mb-8">
          <div className="p-6 border-b border-gray-200 dark:border-gray-700">
            <div className="flex justify-between items-center">
              <div className="flex items-center">
                <Settings className="h-6 w-6 mr-3 text-gray-600 dark:text-gray-400" />
                <h2 className="text-2xl font-semibold text-gray-900 dark:text-gray-100">Informações da Solução</h2>
              </div>
              {(nomeSolucao || fontesRaw || arquivos.length > 0) && (
                <Button
                  onClick={resetForm}
                  variant="ghost"
                  size="sm"
                >
                  <Trash2 className="h-4 w-4 mr-2" />
                  Limpar
                </Button>
              )}
            </div>
          </div>
          <div className="p-6 space-y-6">
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="space-y-2">
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300">
                  Nome da Solução *
                </label>
                <Input
                  placeholder="Ex: ChatGPT, Claude, Gemini..."
                  value={nomeSolucao}
                  onChange={(e) => setNomeSolucao(e.target.value)}
                  disabled={isLoading}
                />
                {errors.nomeSolucao && (
                  <p className="text-sm text-red-600 dark:text-red-400">{errors.nomeSolucao}</p>
                )}
              </div>

              <div className="space-y-2">
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300">
                  Autor da Avaliação *
                </label>
                <Input
                  placeholder="Seu nome completo"
                  value={autor}
                  onChange={(e) => setAutor(e.target.value)}
                  disabled={isLoading}
                />
                {errors.autor && (
                  <p className="text-sm text-red-600 dark:text-red-400">{errors.autor}</p>
                )}
              </div>
            </div>

            <div className="space-y-2">
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300">
                Fontes de Informação * (uma por linha)
              </label>
              <Textarea
                placeholder={`https://exemplo.com/politica-privacidade
https://exemplo.com/documentacao  
Manual do usuário v2.0
Entrevista com fornecedor em 15/01/2024
...`}
                value={fontesRaw}
                onChange={(e) => setFontesRaw(e.target.value)}
                rows={6}
                disabled={isLoading}
              />
              {errors.fontes && (
                <p className="text-sm text-red-600 dark:text-red-400">{errors.fontes}</p>
              )}
              {fontesRaw && (
                <p className="text-sm text-green-600 dark:text-green-400">
                  ✅ {parseSourcesFromText(fontesRaw).length} fonte(s) identificada(s)
                </p>
              )}
            </div>

            <div className="space-y-2">
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300">
                Documentos Adicionais (opcional)
              </label>
              <div className="flex items-center justify-center w-full">
                <label htmlFor="arquivos" className="flex flex-col items-center justify-center w-full h-32 border-2 border-dashed border-gray-300 dark:border-gray-600 rounded-lg cursor-pointer bg-gray-50 dark:bg-gray-800 hover:bg-gray-100 dark:hover:bg-gray-700 transition-colors">
                  <div className="flex flex-col items-center justify-center pt-5 pb-6">
                    <Upload className="w-10 h-10 mb-3 text-gray-400" />
                    <p className="mb-2 text-sm text-gray-500 dark:text-gray-400">
                      <span className="font-semibold">Clique para fazer upload</span> ou arraste e solte
                    </p>
                    <p className="text-xs text-gray-500 dark:text-gray-400">PDF, DOC, DOCX, TXT (MAX. 10MB)</p>
                  </div>
                  <input 
                    id="arquivos" 
                    type="file" 
                    multiple 
                    accept=".pdf,.doc,.docx,.txt"
                    onChange={handleFileChange}
                    disabled={isLoading}
                    className="hidden" 
                  />
                </label>
              </div>
              
              {errors.files && (
                <p className="text-sm text-red-600 dark:text-red-400">{errors.files}</p>
              )}
              
              {arquivos.length > 0 && (
                <div className="space-y-2">
                  {arquivos.map((arquivo, index) => (
                    <div key={index} className="flex items-center justify-between bg-gray-100 dark:bg-gray-800 p-3 rounded-lg">
                      <div className="flex items-center">
                        <FileText className="h-5 w-5 mr-3 text-gray-500" />
                        <span className="text-sm font-medium">{truncateText(arquivo.name, 40)}</span>
                      </div>
                      <span className="text-xs text-gray-500">
                        {(arquivo.size / 1024 / 1024).toFixed(2)} MB
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="flex justify-center pt-6">
              <Button
                onClick={handleSubmit}
                disabled={isLoading || !apiStatus}
                size="lg"
                className="px-12"
              >
                {isLoading ? (
                  <>
                    <Loader2 className="mr-2 h-5 w-5 animate-spin" />
                    Processando...
                  </>
                ) : (
                  <>
                    <Search className="mr-2 h-5 w-5" />
                    Iniciar Avaliação
                  </>
                )}
              </Button>
            </div>
          </div>
        </Card>

        {/* RESULTADO */}
        {resultado && (
          <Card className="mb-8">
            <div className="p-6 border-b border-gray-200 dark:border-gray-700">
              <div className="flex justify-between items-center">
                <div className="flex items-center">
                  <CheckCircle className="h-6 w-6 mr-3 text-green-600 dark:text-green-400" />
                  <h2 className="text-2xl font-semibold text-gray-900 dark:text-gray-100">Resultado da Avaliação</h2>
                </div>
                <Button
                  onClick={handleDownloadPdf}
                  variant="primary"
                >
                  <Download className="mr-2 h-4 w-4" />
                  Baixar PDF
                </Button>
              </div>
            </div>
            <div className="p-6">
              <div className="bg-gray-50 dark:bg-gray-800 p-6 rounded-lg max-h-[600px] overflow-y-auto border border-gray-200 dark:border-gray-700">
                <pre className="whitespace-pre-wrap text-sm font-mono leading-relaxed text-gray-800 dark:text-gray-200">
                  {resultado}
                </pre>
              </div>
            </div>
          </Card>
        )}

        {/* HISTÓRICO */}
        {historico.length > 0 && (
          <Card className="mb-8">
            <div className="p-6 border-b border-gray-200 dark:border-gray-700">
              <div className="flex items-center">
                <History className="h-6 w-6 mr-3 text-gray-600 dark:text-gray-400" />
                <h2 className="text-2xl font-semibold text-gray-900 dark:text-gray-100">Histórico de Avaliações</h2>
              </div>
            </div>
            <div className="p-6">
              <div className="space-y-4">
                {historico.slice().reverse().map((h, i) => (
                  <div key={i} className="border-l-4 border-blue-500 pl-6 py-4 bg-gray-50 dark:bg-gray-800 rounded-r-lg hover:bg-gray-100 dark:hover:bg-gray-700 transition-colors">
                    <div className="flex justify-between items-start">
                      <div>
                        <h3 className="font-bold text-lg text-gray-900 dark:text-gray-100">{h.nome_solucao}</h3>
                        <p className="text-gray-600 dark:text-gray-400 mt-1 flex items-center">
                          <span className="mr-2">👤</span>
                          {h.autor}
                        </p>
                        <p className="text-gray-500 dark:text-gray-500 text-sm mt-1 flex items-center">
                          <span className="mr-2">📅</span>
                          {h.timestamp}
                        </p>
                      </div>
                      <div className="bg-blue-100 dark:bg-blue-900/30 text-blue-800 dark:text-blue-300 px-4 py-2 rounded-full text-sm font-semibold">
                        📚 {h.fontes.length} fonte{h.fontes.length !== 1 ? 's' : ''}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </Card>
        )}

        {/* CHAT */}
        {resultado && (
          <Card>
            <div className="p-6 border-b border-gray-200 dark:border-gray-700">
              <div className="flex items-center">
                <MessageSquare className="h-6 w-6 mr-3 text-gray-600 dark:text-gray-400" />
                <h2 className="text-2xl font-semibold text-gray-900 dark:text-gray-100">Chat sobre a Avaliação</h2>
              </div>
            </div>
            <div className="p-6">
              <div className="bg-gray-50 dark:bg-gray-800 rounded-lg h-96 overflow-y-auto mb-4 p-4 border border-gray-200 dark:border-gray-700">
                {chat.length === 0 ? (
                  <div className="text-center h-full flex flex-col justify-center items-center">
                    <MessageSquare className="h-16 w-16 mb-4 text-gray-400 animate-bounce" />
                    <p className="text-xl font-semibold text-gray-600 dark:text-gray-400 mb-4">
                      Faça perguntas sobre a avaliação
                    </p>
                    <div className="space-y-3 max-w-md">
                      <div className="bg-white dark:bg-gray-900 px-4 py-2 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700">
                        <p className="text-sm text-gray-700 dark:text-gray-300">"Quais os principais riscos identificados?"</p>
                      </div>
                      <div className="bg-white dark:bg-gray-900 px-4 py-2 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700">
                        <p className="text-sm text-gray-700 dark:text-gray-300">"Como melhorar a segurança?"</p>
                      </div>
                      <div className="bg-white dark:bg-gray-900 px-4 py-2 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700">
                        <p className="text-sm text-gray-700 dark:text-gray-300">"Está em conformidade com a LGPD?"</p>
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="space-y-4">
                    {chat.map((c, i) => (
                      <div
                        key={i}
                        className={`p-4 rounded-2xl max-w-[80%] ${
                          c.autor === "Você"
                            ? "bg-blue-600 text-white ml-auto"
                            : "bg-white dark:bg-gray-900 text-gray-900 dark:text-gray-100 border border-gray-200 dark:border-gray-700"
                        }`}
                      >
                        <div className="flex justify-between items-center mb-2">
                          <span className="font-semibold text-sm">
                            {c.autor === "Você" ? "👤 Você" : "🤖 IA"}
                          </span>
                          <span className={`text-xs ${c.autor === "Você" ? "text-blue-200" : "text-gray-500 dark:text-gray-400"}`}>
                            {c.timestamp}
                          </span>
                        </div>
                        <p className="whitespace-pre-wrap leading-relaxed">{c.msg}</p>
                      </div>
                    ))}
                    
                    {isChatLoading && (
                      <div className="bg-white dark:bg-gray-900 p-4 rounded-2xl max-w-[80%] border border-gray-200 dark:border-gray-700">
                        <div className="flex items-center text-gray-600 dark:text-gray-400">
                          <Loader2 className="h-4 w-4 animate-spin mr-3" />
                          <span className="animate-pulse">🤖 IA está pensando...</span>
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>

              <div className="flex gap-3">
                <div className="flex-1">
                  <Input
                    value={chatInput}
                    onChange={(e) => setChatInput(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && !isChatLoading && !isLoading && chatInput.trim() && handleChat()}
                    placeholder="Digite sua pergunta sobre a avaliação..."
                    disabled={isChatLoading || isLoading}
                    maxLength={500}
                  />
                  {chatInput && (
                    <p className="text-xs text-gray-500 dark:text-gray-400 mt-1 text-right">
                      {chatInput.length}/500 caracteres
                    </p>
                  )}
                </div>
                <Button
                  onClick={handleChat}
                  disabled={isChatLoading || isLoading || !chatInput.trim()}
                  size="md"
                  className="px-4"
                >
                  {isChatLoading ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Send className="h-4 w-4" />
                  )}
                </Button>
              </div>
            </div>
          </Card>
        )}

        {/* FOOTER */}
        <footer className="mt-16 text-center py-8 border-t border-gray-200 dark:border-gray-700">
          <div className="space-y-3 text-sm text-gray-500 dark:text-gray-400">
            <div className="flex justify-center items-center space-x-6 flex-wrap gap-2">
              <div className="flex items-center space-x-2">
                <Globe className="h-4 w-4" />
                <span><strong>Sessão:</strong> {sessionId.substring(0, 16)}...</span>
              </div>
              <div className="flex items-center space-x-2">
                <span>🌐</span>
                <span><strong>API:</strong> {APP_CONFIG.API_BASE_URL}</span>
              </div>
              <div className="flex items-center space-x-2">
                <span>⚡</span>
                <span><strong>Status:</strong> 
                  <span className={apiStatus ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'}>
                    {apiStatus ? ' Conectado' : ' Desconectado'}
                  </span>
                </span>
              </div>
            </div>
            <p className="text-gray-500 dark:text-gray-400">
              © 2024 Sistema de Avaliação de IA • Versão 2.0
            </p>
          </div>
        </footer>
      </div>
    </div>
  );
};

// =====================
// APP PRINCIPAL
// =====================
const App: React.FC = () => {
  return (
    <ThemeProvider>
      <AppContent />
    </ThemeProvider>
  );
};

export default App;