"use client";

import React, { useMemo, useState, useEffect, createContext, useContext } from "react";
import axios from "axios";
import {
  Shield, Moon, Sun, MessageSquare, History as HistoryIcon,
  Download, ChevronLeft, ChevronRight, Send, Upload, X,
  FileIcon, LogOut, User, Lock, LogIn
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

// Configuração da API baseando-se no ambiente
const getApiBase = (): string => {
  if (import.meta.env.VITE_API_BASE) return import.meta.env.VITE_API_BASE as string;
  return 'https://agentepbd-production.up.railway.app';
};

const API_BASE = getApiBase();

// --- Contexto de Tema ---
const ThemeContext = createContext<{ theme: "light" | "dark"; toggle: () => void } | null>(null);

const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [theme, setTheme] = useState<"light" | "dark">("light");
  
  useEffect(() => {
    document.documentElement.classList.remove("light", "dark");
    document.documentElement.classList.add(theme);
  }, [theme]);

  const toggle = () => setTheme((t) => (t === "light" ? "dark" : "light"));
  
  return (
    <ThemeContext.Provider value={{ theme, toggle }}>
      {children}
    </ThemeContext.Provider>
  );
};

const useTheme = () => {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme deve ser usado dentro de ThemeProvider");
  return ctx;
};

// --- Componente Principal ---
function AppContent(): JSX.Element {
  const { theme, toggle } = useTheme();
  
  // O sessionId é fixo por carregamento de página para vincular uploads ao relatório
  const sessionId = useMemo(() => "sess_" + Math.random().toString(36).slice(2, 10), []);

  // Estados da Aplicação
  const [nomeSolucao, setNomeSolucao] = useState("");
  const [fontes, setFontes] = useState("");
  const [loading, setLoading] = useState(false);
  const [resultado, setResultado] = useState<string | null>(null);
  const [historico, setHistorico] = useState<any[]>([]);
  const [historicoAberto, setHistoricoAberto] = useState(true);
  const [chatMessages, setChatMessages] = useState<any[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [apiStatus, setApiStatus] = useState<"online" | "offline">("offline");
  
  // Lista de arquivos prontos para avaliação
  const [uploadedFiles, setUploadedFiles] = useState<{name: string, path: string}[]>([]);
  const [uploading, setUploading] = useState(false);

  // Estados de Login
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loginError, setLoginError] = useState("");
  const [token, setToken] = useState<string | null>(typeof window !== 'undefined' ? localStorage.getItem("token") : null);

  // Monitorização da API Backend
  useEffect(() => {
    const check = async () => {
      try { 
        await axios.get(`${API_BASE}/health`); 
        setApiStatus("online"); 
      } catch { 
        setApiStatus("offline"); 
      }
    };
    check();
    const id = setInterval(check, 15000);
    return () => clearInterval(id);
  }, []);

  // Lógica de Autenticação para o endpoint /login do FastAPI
  const handleManualLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginError("");
    try {
      const response = await axios.post(`${API_BASE}/login`, {
        username: username.trim(),
        password: password.trim(),
      });
      const { access_token } = response.data;
      setToken(access_token);
      localStorage.setItem("token", access_token);
    } catch (err: any) {
      setLoginError(err.response?.data?.detail || "Erro na ligação com o servidor.");
    }
  };

  // Lógica de Auditoria Ajustada para vincular o sessionId
  const handleAvaliacao = async () => {
    if (!nomeSolucao.trim()) return alert("Por favor, indique o nome da solução.");
    
    const linksArr = fontes.split("\n").filter(f => f.trim() !== "");
    if (linksArr.length === 0 && uploadedFiles.length === 0) {
      return alert("Forneça pelo menos um link ou um arquivo para análise.");
    }

    setLoading(true);
    try {
      const res = await axios.post(`${API_BASE}/avaliar_privacidade`, 
        { 
          session_id: sessionId, 
          nome_solucao: nomeSolucao, 
          fontes: linksArr
        },
        { headers: { 'Authorization': `Bearer ${token}` } }
      );
      const content = res.data?.resultado || "Relatório gerado sem conteúdo.";
      setResultado(content);
      setHistorico(prev => [...prev, { 
        session_id: sessionId, 
        solucao: nomeSolucao, 
        data: new Date().toLocaleString(), 
        resultado: content 
      }]);
    } catch (err: any) {
      setResultado(`❌ Erro na Auditoria: ${err.response?.data?.detail || err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleSendChat = async () => {
    if (!chatInput.trim()) return;
    const userMsg = chatInput.trim();
    setChatMessages(prev => [...prev, { role: "user", content: userMsg }]);
    setChatInput("");
    try {
      const res = await axios.post(`${API_BASE}/chat`, 
        { session_id: sessionId, pergunta: userMsg },
        { headers: { 'Authorization': `Bearer ${token}` } }
      );
      setChatMessages(prev => [...prev, { role: "assistant", content: res.data?.resposta }]);
    } catch {
      setChatMessages(prev => [...prev, { role: "assistant", content: "Erro ao processar resposta do chat." }]);
    }
  };

  // Upload para o endpoint especializado que armazena o texto no backend
  // Upload para o endpoint especializado que armazena o texto no backend
  const handleFileUpload = async (files: FileList) => {
    setUploading(true);
    
    for (let i = 0; i < files.length; i++) {
      const file = files[i];
      const formData = new FormData();
      
      // O nome do campo deve ser exatamente "file" para coincidir com o backend
      formData.append("file", file);

      try {
        const response = await axios.post(`${API_BASE}/upload/${sessionId}`, formData, {
          headers: { 
            // REMOVIDO: "Content-Type": "multipart/form-data" 
            // O axios/navegador precisa definir isso automaticamente com o 'boundary' correto.
            'Authorization': `Bearer ${token}` 
          },
        });

        // O backend retorna {"status": "sucesso", "filename": file.filename}
        setUploadedFiles((prev) => [
          ...prev, 
          { name: file.name, path: response.data.filename }
        ]);
        
      } catch (error: any) {
        console.error("Erro ao fazer upload:", error);
        const errorMsg = error.response?.data?.detail || `Erro ao carregar o arquivo ${file.name}`;
        alert(errorMsg);
      }
    }
    setUploading(false);
  };

  const removeFile = (index: number) => {
    setUploadedFiles(prev => prev.filter((_, i) => i !== index));
  };

  const handleLogout = () => {
    setToken(null);
    localStorage.removeItem("token");
  };

  if (!token) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-blue-50 to-indigo-100 dark:from-gray-950 dark:to-gray-900 p-4">
        <div className="bg-white dark:bg-gray-900 p-8 rounded-3xl shadow-2xl w-full max-w-md border dark:border-gray-800 transition-all">
          <div className="text-center mb-8">
            <Shield className="w-16 h-16 text-blue-600 mx-auto mb-4" />
            <h1 className="text-2xl font-bold dark:text-white tracking-tight">Portal do Auditor</h1>
            <p className="text-gray-500 dark:text-gray-400 mt-2">Acesso Restrito - Agente PBD</p>
          </div>
          <form onSubmit={handleManualLogin} className="space-y-4">
            <div className="relative">
              <User className="absolute left-3 top-3.5 text-gray-400" size={18} />
              <input 
                className="w-full pl-10 p-3 bg-gray-50 dark:bg-gray-800 border rounded-xl dark:border-gray-700 outline-none focus:ring-2 ring-blue-500 text-sm"
                placeholder="Utilizador" 
                value={username} 
                onChange={e => setUsername(e.target.value)} 
                required 
              />
            </div>
            <div className="relative">
              <Lock className="absolute left-3 top-3.5 text-gray-400" size={18} />
              <input 
                className="w-full pl-10 p-3 bg-gray-50 dark:bg-gray-800 border rounded-xl dark:border-gray-700 outline-none focus:ring-2 ring-blue-500 text-sm"
                type="password" 
                placeholder="Senha" 
                value={password} 
                onChange={e => setPassword(e.target.value)} 
                required 
              />
            </div>
            {loginError && <div className="text-red-500 text-xs font-medium bg-red-50 dark:bg-red-900/20 p-3 rounded-lg border border-red-100 dark:border-red-800">{loginError}</div>}
            <button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white py-3.5 rounded-xl font-bold shadow-lg transition-all active:scale-95 flex items-center justify-center gap-2">
              <LogIn size={20} /> Entrar no Sistema
            </button>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-screen bg-gray-50 dark:bg-gray-950 text-gray-900 dark:text-gray-100 overflow-hidden transition-colors">
      <aside className={`${historicoAberto ? "w-72" : "w-16"} bg-white dark:bg-gray-900 border-r border-gray-200 dark:border-gray-800 transition-all duration-300 flex flex-col z-20`}>
        <div className="p-4 border-b dark:border-gray-800 flex items-center justify-between">
          {historicoAberto && <span className="font-bold flex items-center gap-2 text-sm"><HistoryIcon size={18}/> Histórico</span>}
          <button onClick={() => setHistoricoAberto(!historicoAberto)} className="p-2 hover:bg-gray-100 dark:hover:bg-gray-800 rounded-lg">
            {historicoAberto ? <ChevronLeft size={20}/> : <ChevronRight size={20}/>}
          </button>
        </div>
        {historicoAberto && (
          <div className="flex-1 overflow-y-auto p-3 space-y-2">
            {historico.slice().reverse().map((item, idx) => (
              <div 
                key={idx} 
                onClick={() => setResultado(item.resultado)}
                className="p-3 rounded-xl bg-gray-50 dark:bg-gray-800 hover:bg-blue-50 dark:hover:bg-blue-900/20 cursor-pointer border dark:border-gray-700 transition-colors"
              >
                <p className="font-bold text-xs truncate">{item.solucao}</p>
                <p className="text-[10px] text-gray-500">{item.data}</p>
              </div>
            ))}
          </div>
        )}
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 bg-white dark:bg-gray-900 border-b border-gray-200 dark:border-gray-800 flex items-center justify-between px-6">
          <div className="flex items-center gap-3">
            <Shield className="text-blue-600 w-8 h-8" />
            <h1 className="text-lg font-black tracking-tighter">AGENTE <span className="text-blue-600">PBD</span></h1>
            <div className={`ml-4 px-2 py-1 rounded-full text-[10px] font-bold uppercase ${apiStatus === 'online' ? 'bg-green-100 text-green-600' : 'bg-red-100 text-red-600'}`}>
              {apiStatus}
            </div>
          </div>
          <div className="flex items-center gap-4">
            <button onClick={toggle} className="p-2 rounded-full hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors">
              {theme === 'light' ? <Moon size={20}/> : <Sun className="text-yellow-400" size={20}/>}
            </button>
            <div className="h-6 w-px bg-gray-200 dark:bg-gray-800"></div>
            <button onClick={handleLogout} className="p-2 text-gray-400 hover:text-red-500 transition-colors">
              <LogOut size={20} />
            </button>
          </div>
        </header>

        <main className="flex-1 p-6 grid grid-cols-1 lg:grid-cols-2 gap-6 overflow-hidden">
          <section className="flex flex-col gap-6 overflow-y-auto pr-2 custom-scrollbar">
            <div className="bg-white dark:bg-gray-900 p-6 rounded-2xl shadow-sm border border-gray-200 dark:border-gray-800 space-y-4">
              <h2 className="text-lg font-bold">Nova Auditoria</h2>
              <input 
                className="w-full p-3 bg-gray-50 dark:bg-gray-800 border rounded-xl dark:border-gray-700 outline-none text-sm"
                placeholder="Nome da Solução/App..." 
                value={nomeSolucao} 
                onChange={e => setNomeSolucao(e.target.value)} 
              />
              <textarea 
                className="w-full p-3 bg-gray-50 dark:bg-gray-800 border rounded-xl dark:border-gray-700 outline-none h-32 resize-none text-sm"
                placeholder="Introduza os links das fontes (um por linha)..."
                value={fontes}
                onChange={e => setFontes(e.target.value)}
              />
              
              <div className="space-y-3 p-4 border-2 border-dashed border-gray-200 dark:border-gray-700 rounded-xl">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-semibold uppercase tracking-wider">Documentos de Referência (PDF/Docx)</label>
                  <label className="cursor-pointer bg-blue-50 dark:bg-blue-900/30 text-blue-600 p-2 rounded-lg hover:bg-blue-100 transition-colors">
                    <Upload size={18} className="inline mr-2" />
                    <span className="text-[10px] uppercase font-bold">Selecionar</span>
                    <input type="file" multiple accept=".pdf,.docx,.txt" onChange={(e) => handleFileUpload(e.target.files!)} className="hidden" />
                  </label>
                </div>
                {uploading && <p className="text-[10px] text-blue-500 animate-pulse font-bold uppercase tracking-widest">A extrair texto dos arquivos...</p>}
                <div className="flex flex-wrap gap-2">
                  {uploadedFiles.map((file, idx) => (
                    <div key={idx} className="flex items-center gap-2 text-[10px] bg-gray-100 dark:bg-gray-800 px-3 py-2 rounded-full border dark:border-gray-700 group transition-all">
                      <FileIcon size={12} className="text-gray-500" />
                      <span className="max-w-[120px] truncate">{file.name}</span>
                      <button onClick={() => removeFile(idx)} className="text-gray-400 hover:text-red-500"><X size={12} /></button>
                    </div>
                  ))}
                </div>
              </div>

              <button 
                onClick={handleAvaliacao} 
                disabled={loading || uploading}
                className="w-full bg-blue-600 hover:bg-blue-700 text-white py-3.5 rounded-xl font-bold disabled:opacity-50 transition-all flex items-center justify-center gap-2"
              >
                {loading ? <div className="h-5 w-5 border-2 border-white/30 border-t-white animate-spin rounded-full"></div> : "Gerar Relatório de Privacidade"}
              </button>
            </div>

            <div className="flex-1 min-h-[400px] bg-white dark:bg-gray-900 rounded-2xl border dark:border-gray-800 flex flex-col shadow-sm overflow-hidden">
              <div className="p-4 border-b dark:border-gray-800 font-bold text-sm flex items-center gap-2">
                <MessageSquare size={18} className="text-blue-600"/> Chat Auditor
              </div>
              <div className="flex-1 overflow-y-auto p-4 space-y-4 bg-gray-50/50 dark:bg-gray-950/50">
                {chatMessages.length === 0 && (
                   <p className="text-center text-xs text-gray-400 mt-10">Inicie uma auditoria para tirar dúvidas sobre as evidências.</p>
                )}
                {chatMessages.map((msg, i) => (
                  <div key={i} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                    <div className={`max-w-[85%] p-3 rounded-2xl text-xs ${msg.role === 'user' ? 'bg-blue-600 text-white' : 'bg-white dark:bg-gray-800 shadow-sm border dark:border-gray-700'}`}>
                      <ReactMarkdown>{msg.content}</ReactMarkdown>
                    </div>
                  </div>
                ))}
              </div>
              <div className="p-4 border-t dark:border-gray-800 flex gap-2">
                <input 
                  className="flex-1 bg-gray-50 dark:bg-gray-800 border dark:border-gray-700 rounded-xl px-4 text-xs outline-none focus:ring-1 ring-blue-500"
                  placeholder="Perguntar sobre as evidências..."
                  value={chatInput}
                  onChange={e => setChatInput(e.target.value)}
                  onKeyDown={e => e.key === 'Enter' && handleSendChat()}
                />
                <button onClick={handleSendChat} className="p-3 bg-blue-600 text-white rounded-xl hover:bg-blue-700 transition-colors">
                  <Send size={18}/>
                </button>
              </div>
            </div>
          </section>

          <section className="bg-white dark:bg-gray-900 rounded-2xl border dark:border-gray-800 shadow-sm flex flex-col overflow-hidden">
            <div className="p-4 border-b dark:border-gray-800 flex justify-between items-center bg-white dark:bg-gray-900 z-10">
              <h2 className="font-bold text-sm">Relatório de Auditoria</h2>
              <button 
                onClick={() => window.open(`${API_BASE}/download_relatorio?session_id=${sessionId}&format=pdf`)}
                disabled={!resultado}
                className="p-2 text-red-500 hover:bg-red-50 dark:hover:bg-red-900/20 rounded-lg disabled:opacity-20"
              >
                <Download size={20}/>
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-6 bg-gray-50/30 dark:bg-gray-950/30 custom-scrollbar">
              {resultado ? (
                <div className="prose prose-sm dark:prose-invert max-w-none">
                  <ReactMarkdown 
                    remarkPlugins={[remarkGfm]}
                    components={{
                      h1: ({node, ...props}) => <h1 className="text-lg font-black text-blue-600 border-b pb-2 mb-4" {...props} />,
                      h2: ({node, ...props}) => <h2 className="text-base font-bold text-indigo-500 mt-6 mb-2" {...props} />,
                      table: ({node, ...props}) => <div className="my-4 overflow-x-auto"><table className="w-full text-[10px] border-collapse border border-gray-300 dark:border-gray-700" {...props} /></div>,
                      th: ({node, ...props}) => <th className="bg-gray-100 dark:bg-gray-800 p-2 border border-gray-300 dark:border-gray-700 font-bold" {...props} />,
                      td: ({node, ...props}) => <td className="p-2 border border-gray-300 dark:border-gray-700" {...props} />,
                    }}
                  >
                    {resultado}
                  </ReactMarkdown>
                </div>
              ) : (
                <div className="h-full flex flex-col items-center justify-center text-gray-400 opacity-20">
                  <Shield size={80} className="mb-4" />
                  <p className="font-medium text-xs">Nenhum relatório gerado para esta sessão.</p>
                </div>
              )}
            </div>
          </section>
        </main>
      </div>
    </div>
  );
}

export default function App(): JSX.Element {
  return (
    <ThemeProvider>
      <AppContent />
    </ThemeProvider>
  );
}