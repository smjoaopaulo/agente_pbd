"use client";

import React, { useMemo, useState, useEffect, createContext, useContext } from "react";
import axios from "axios";
import {
  Shield,
  Moon,
  Sun,
  MessageSquare,
  History as HistoryIcon,
  Download,
  ChevronLeft,
  ChevronRight,
  Send,
  Upload,
  X,
  FileIcon,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const getApiBase = (): string => {
  if (import.meta.env.VITE_API_BASE) {
    return import.meta.env.VITE_API_BASE as string;
  }
  if (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1') {
    return 'http://localhost:8000'; 
  }
  return 'https://agentepbd-production.up.railway.app';
};

const API_BASE = getApiBase();

// Tipos
type HistoryItem = {
  session_id: string;
  solucao: string;
  autor?: string;
  data?: string;
  resultado: string;
  usando_backup?: boolean;
  fontes_falharam?: string[];
};

type ChatMessage = { role: "user" | "assistant"; content: string };

type UploadedFile = {
  file: File;
  name: string;
  size: number;
  type: string;
};

// Contexto de Tema
const ThemeContext = createContext<{ theme: "light" | "dark"; toggle: () => void } | null>(null);
const useTheme = () => {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used inside ThemeProvider");
  return ctx;
};

const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [theme, setTheme] = useState<"light" | "dark">("light");
  useEffect(() => {
    document.documentElement.classList.remove("light", "dark");
    document.documentElement.classList.add(theme);
  }, [theme]);
  return (
    <ThemeContext.Provider
      value={{ theme, toggle: () => setTheme((t) => (t === "light" ? "dark" : "light")) }}
    >
      {children}
    </ThemeContext.Provider>
  );
};

const ThemeToggle: React.FC = () => {
  const { theme, toggle } = useTheme();
  return (
    <button
      onClick={toggle}
      className="p-2 rounded-full hover:bg-gray-200 dark:hover:bg-gray-700"
      aria-label="Alternar tema"
    >
      {theme === "light" ? <Moon className="w-5 h-5" /> : <Sun className="w-5 h-5 text-yellow-400" />}
    </button>
  );
};

export default function App(): JSX.Element {
  const sessionId = useMemo(() => "sess_" + Math.random().toString(36).slice(2, 10), []);

  const [nomeSolucao, setNomeSolucao] = useState("");
  const [autor, setAutor] = useState("");
  const [fontes, setFontes] = useState("");
  const [loading, setLoading] = useState(false);
  const [resultado, setResultado] = useState<string | null>(null);
  const [usandoBackup, setUsandoBackup] = useState(false);
  const [fontesFalharam, setFontesFalharam] = useState<string[]>([]);

  const [historico, setHistorico] = useState<HistoryItem[]>([]);
  const [historicoAberto, setHistoricoAberto] = useState(true);

  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);

  const [uploadedFiles, setUploadedFiles] = useState<UploadedFile[]>([]);
  const [isDragging, setIsDragging] = useState(false);

  const [apiStatus, setApiStatus] = useState<"online" | "offline">("offline");

  // --- Estados para Documentação ---
  const [showDoc, setShowDoc] = useState(false);
  const [docData, setDocData] = useState<any>(null);
  
  useEffect(() => {
    const check = async () => {
      try {
        await axios.get(`${API_BASE}/`);
        setApiStatus("online");
      } catch {
        setApiStatus("offline");
      }
    };
    check();
    const id = setInterval(check, 10_000);
    return () => clearInterval(id);
  }, []);

  // --- Funções de Documentação ---
  const fetchAjuda = async () => {
    try {
      const res = await axios.get(`${API_BASE}/ajuda`);
      setDocData(res.data);
      setShowDoc(true);
    } catch (err) {
      console.error("Erro ao carregar documentação:", err);
      alert("Não foi possível carregar a documentação no momento.");
    }
  };

  // --- Funções de Upload ---
  const handleFileSelect = (files: FileList | null) => {
    if (!files) return;
    const allowedTypes = ['.pdf', '.doc', '.docx', '.txt'];
    const maxSize = 10 * 1024 * 1024;
    
    const newFiles: UploadedFile[] = [];
    Array.from(files).forEach(file => {
      const ext = '.' + file.name.split('.').pop()?.toLowerCase();
      if (!allowedTypes.includes(ext)) {
        alert(`Arquivo ${file.name} não permitido.`);
        return;
      }
      if (file.size > maxSize) {
        alert(`Arquivo ${file.name} excede 10MB`);
        return;
      }
      newFiles.push({ file, name: file.name, size: file.size, type: file.type });
    });
    setUploadedFiles(prev => [...prev, ...newFiles]);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    handleFileSelect(e.dataTransfer.files);
  };

  const removeFile = (index: number) => {
    setUploadedFiles(prev => prev.filter((_, i) => i !== index));
  };

  const uploadFilesToServer = async () => {
    if (uploadedFiles.length === 0) return;
    const formData = new FormData();
    uploadedFiles.forEach(uf => formData.append('file', uf.file));
    try {
      await axios.post(`${API_BASE}/upload_and_analyze/${sessionId}`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });
    } catch (error) {
      console.error('Erro upload:', error);
    }
  };

  // --- Funções Principais ---
  const handleAvaliacao = async () => {
    if (!nomeSolucao.trim()) {
      alert("Por favor, preencha o Nome da Solução.");
      return;
    }

    const temLinks = fontes.trim().length > 0;
    const temArquivos = uploadedFiles.length > 0;

    if (!temLinks && !temArquivos) {
      alert("Você precisa fornecer pelo menos uma Fonte (link) OU fazer upload de um documento para análise.");
      return;
    }

    let fontesArr = fontes.split("\n").map((f) => f.trim()).filter(Boolean);

    if (fontesArr.length === 0 && temArquivos) {
      fontesArr = ["(Análise baseada nos arquivos enviados em anexo)"];
    }

    fontesArr = fontesArr.map((fonte) => {
      const f = fonte.toLowerCase();
      if (f.startsWith("(")) return fonte;
      if (f.includes(".") && !f.startsWith("http://") && !f.startsWith("https://")) {
        return `https://${f}`;
      }
      return f;
    });

    setLoading(true);
    setResultado(null);
    setUsandoBackup(false);
    setFontesFalharam([]);

    try {
      if (uploadedFiles.length > 0) await uploadFilesToServer();

      const res = await axios.post(
        `${API_BASE}/avaliar_privacidade`,
        { session_id: sessionId, nome_solucao: nomeSolucao, fontes: fontesArr },
        { timeout: 300000 }
      );

      const md = res.data?.resultado ?? "Sem conteúdo.";
      setResultado(md);
      setUsandoBackup(res.data?.usando_backup || false);
      setFontesFalharam(res.data?.fontes_falharam || []);

      setHistorico((h) => [...h, {
        session_id: sessionId,
        solucao: nomeSolucao,
        autor: autor || undefined,
        data: new Date().toLocaleString(),
        resultado: md,
        usando_backup: res.data?.usando_backup,
        fontes_falharam: res.data?.fontes_falharam,
      }]);

    } catch (err: any) {
      console.error("Erro avaliação:", err);
      const msg = err?.response?.data?.detail || err?.message || String(err);
      setResultado(`❌ Erro: ${msg}`);
    } finally {
      setLoading(false);
    }
  };

  const handleSendChat = async () => {
    if (!chatInput.trim()) return;
    const userMsg: ChatMessage = { role: "user", content: chatInput.trim() };
    setChatMessages((m) => [...m, userMsg]);
    const texto = chatInput.trim();
    setChatInput("");
    setChatLoading(true);
  
    try {
      const res = await axios.post(`${API_BASE}/chat`, { 
        session_id: sessionId,
        pergunta: texto,
        chat_history: []
      });
      
      const botResposta = res.data?.resposta ?? "Sem resposta.";
      setChatMessages((m) => [...m, { role: "assistant", content: botResposta }]);
    } catch (err: any) {
      console.error("Erro no chat:", err);
      setChatMessages((m) => [...m, { role: "assistant", content: "Erro no chat. Verifique se a sessão foi inicializada." }]);
    } finally {
      setChatLoading(false);
    }
  };

  return (
    <ThemeProvider>
      <div className="flex min-h-screen bg-gradient-to-br from-gray-50 to-indigo-100 dark:from-gray-900 dark:to-gray-800 text-gray-900 dark:text-gray-100">
        
        {/* Sidebar */}
        <aside className={`${historicoAberto ? "w-80" : "w-12"} bg-white dark:bg-gray-900 border-r border-gray-200 dark:border-gray-800 transition-all duration-300 flex flex-col`}>
          <div className="flex items-center justify-between px-4 py-3 border-b border-gray-200 dark:border-gray-800">
            {historicoAberto && <div className="flex items-center gap-2 font-semibold"><HistoryIcon className="w-5 h-5"/> Histórico</div>}
            <button onClick={() => setHistoricoAberto(!historicoAberto)} className="p-1 hover:bg-gray-100 dark:hover:bg-gray-800 rounded">
              {historicoAberto ? <ChevronLeft size={20} /> : <ChevronRight size={20} />}
            </button>
          </div>
          {historicoAberto && (
            <div className="p-3 overflow-y-auto flex-1 space-y-2">
              {historico.slice().reverse().map((it, idx) => (
                <div key={idx} className="p-3 rounded bg-gray-50 dark:bg-gray-800 hover:shadow cursor-pointer" onClick={() => {
                  setResultado(it.resultado);
                  setNomeSolucao(it.solucao);
                }}>
                  <div className="font-medium text-sm">{it.solucao}</div>
                  <div className="text-xs text-gray-400">{it.data}</div>
                </div>
              ))}
            </div>
          )}
        </aside>

        {/* Main Content */}
        <div className="flex-1 flex flex-col h-screen overflow-hidden">
          <header className="flex items-center justify-between px-6 py-4 border-b bg-white/80 dark:bg-gray-900/80 backdrop-blur border-gray-200 dark:border-gray-800">
            <div className="flex items-center gap-3">
              <Shield className="w-8 h-8 text-blue-600" />
              <h1 className="text-xl font-bold">Avaliação de IA & Privacidade</h1>
            </div>
            <div className="flex items-center gap-3">
              <button 
                onClick={fetchAjuda}
                className="flex items-center gap-2 text-sm font-medium px-3 py-1.5 rounded-lg bg-indigo-50 dark:bg-indigo-900/30 text-indigo-600 dark:text-indigo-300 hover:bg-indigo-100 transition-colors border border-indigo-200 dark:border-indigo-800"
              >
                <FileIcon size={16} /> Documentação
              </button>
              <span className={`text-xs px-2 py-1 rounded-full ${apiStatus==="online"?"bg-green-100 text-green-800":"bg-red-100 text-red-800"}`}>
                {apiStatus === "online" ? "Online" : "Offline"}
              </span>
              <ThemeToggle />
            </div>
          </header>

          <main className="p-6 grid grid-cols-1 lg:grid-cols-2 gap-6 flex-1 overflow-hidden">
            <section className="flex flex-col gap-4 overflow-y-auto pr-2 custom-scrollbar">
              <div className="bg-white dark:bg-gray-900 rounded-xl shadow p-6 space-y-4">
                <h2 className="font-semibold text-lg">Nova Avaliação</h2>
                <input 
                  className="w-full p-2 border rounded bg-transparent dark:border-gray-700" 
                  placeholder="Nome da Solução (Obrigatório)" 
                  value={nomeSolucao} onChange={e=>setNomeSolucao(e.target.value)} 
                />
                <input 
                  className="w-full p-2 border rounded bg-transparent dark:border-gray-700" 
                  placeholder="Autor (Opcional)" 
                  value={autor} onChange={e=>setAutor(e.target.value)} 
                />
                <textarea 
                  className="w-full p-2 border rounded bg-transparent dark:border-gray-700" 
                  rows={4} 
                  placeholder={uploadedFiles.length > 0 ? "Links adicionais (opcional)..." : "Links das fontes (obrigatório)..."}
                  value={fontes} onChange={e=>setFontes(e.target.value)} 
                />
                
                <div 
                  onDrop={handleDrop} 
                  onDragOver={e=>{e.preventDefault(); setIsDragging(true)}} 
                  onDragLeave={()=>setIsDragging(false)}
                  className={`border-2 border-dashed rounded-lg p-6 text-center transition-colors ${isDragging ? 'border-blue-500 bg-blue-50' : 'border-gray-300 dark:border-gray-700'}`}
                >
                  <input id="file-up" type="file" multiple accept=".pdf,.doc,.docx,.txt" className="hidden" onChange={e=>handleFileSelect(e.target.files)} />
                  <label htmlFor="file-up" className="cursor-pointer flex flex-col items-center gap-2">
                    <Upload className="text-gray-400"/>
                    <span className="text-sm text-gray-500">Clique ou arraste arquivos (PDF, DOCX)</span>
                  </label>
                </div>

                {uploadedFiles.length > 0 && (
                  <div className="space-y-1">
                    {uploadedFiles.map((f, i) => (
                      <div key={i} className="flex justify-between items-center text-sm bg-gray-50 dark:bg-gray-800 p-2 rounded">
                        <div className="flex items-center gap-2 overflow-hidden">
                          <FileIcon size={14} className="flex-shrink-0 text-blue-500"/>
                          <span className="truncate max-w-[200px]">{f.name}</span>
                        </div>
                        <button onClick={()=>removeFile(i)} className="text-gray-500 hover:text-red-500"><X size={14}/></button>
                      </div>
                    ))}
                  </div>
                )}

                <button 
                  onClick={handleAvaliacao} 
                  disabled={loading}
                  className="w-full bg-blue-600 hover:bg-blue-700 text-white py-2 rounded-lg font-medium disabled:opacity-50 transition-colors"
                >
                  {loading ? "Avaliando..." : "Iniciar Avaliação"}
                </button>
              </div>

              <div className="bg-white dark:bg-gray-900 rounded-xl shadow p-6 flex-1 flex flex-col min-h-[300px]">
                <h2 className="font-semibold mb-3 flex gap-2"><MessageSquare size={20}/> Chat com a IA</h2>
                <div className="flex-1 overflow-y-auto space-y-3 mb-3 p-2 bg-gray-50 dark:bg-gray-800 rounded custom-scrollbar">
                  {chatMessages.length === 0 && <div className="text-center text-gray-400 text-sm mt-10">O chat estará disponível após a avaliação.</div>}
                  {chatMessages.map((m, i) => (
                    <div key={i} className={`p-2 rounded max-w-[85%] text-sm ${m.role==='user'?'ml-auto bg-blue-100 dark:bg-blue-900 text-gray-900 dark:text-gray-100':'bg-white dark:bg-gray-700 text-gray-800 dark:text-gray-200 shadow-sm'}`}>
                      <ReactMarkdown>{m.content}</ReactMarkdown>
                    </div>
                  ))}
                  {chatLoading && <div className="text-xs text-gray-500 animate-pulse">Digitando...</div>}
                </div>
                <div className="flex gap-2">
                  <input 
                    className="flex-1 p-2 border rounded bg-transparent dark:border-gray-700" 
                    placeholder="Faça uma pergunta..." 
                    value={chatInput} onChange={e=>setChatInput(e.target.value)}
                    onKeyDown={e=>e.key==='Enter' && handleSendChat()}
                    disabled={!resultado}
                  />
                  <button onClick={handleSendChat} disabled={!resultado} className="p-2 bg-blue-600 text-white rounded disabled:opacity-50"><Send size={18}/></button>
                </div>
              </div>
            </section>

            <section className="bg-white dark:bg-gray-900 rounded-xl shadow p-6 flex flex-col overflow-hidden h-full border border-gray-200 dark:border-gray-800">
              <div className="flex justify-between items-center mb-4">
                <h2 className="font-semibold text-lg">Relatório Gerado</h2>
                <div className="flex gap-2">
                  <button onClick={() => window.open(`${API_BASE}/download_relatorio?session_id=${sessionId}&format=pdf`)} disabled={!resultado} className="flex items-center gap-1 text-sm text-red-600 hover:bg-red-50 p-1 rounded disabled:opacity-50 transition-colors">
                    <Download size={16}/> PDF
                  </button>
                  <button onClick={() => window.open(`${API_BASE}/download_relatorio?session_id=${sessionId}&format=docx`)} disabled={!resultado} className="flex items-center gap-1 text-sm text-blue-600 hover:bg-blue-50 p-1 rounded disabled:opacity-50 transition-colors">
                    <Download size={16}/> DOCX
                  </button>
                </div>
              </div>

              {fontesFalharam.length > 0 && (
                <div className="mb-2 p-2 text-sm bg-red-100 text-red-800 rounded border border-red-200">
                  ❌ Erro ao acessar: {fontesFalharam.join(", ")}
                </div>
              )}

              <div className="flex-1 overflow-y-auto rounded-lg p-4 bg-gray-50 dark:bg-gray-800 custom-scrollbar border border-gray-200 dark:border-gray-700">
                {resultado ? (
                  <ReactMarkdown 
                    remarkPlugins={[remarkGfm]}
                    components={{
                      h1: ({node, ...props}) => <h1 className="text-2xl font-extrabold mt-8 mb-4 pb-2 border-b-2 border-gray-200 dark:border-gray-600 text-blue-800 dark:text-blue-300" {...props} />,
                      h2: ({node, ...props}) => <h2 className="text-xl font-bold mt-6 mb-3 text-indigo-700 dark:text-indigo-400" {...props} />,
                      h3: ({node, ...props}) => <h3 className="text-lg font-semibold mt-4 mb-2 text-gray-800 dark:text-gray-200" {...props} />,
                      p: ({node, ...props}) => <p className="mb-3 leading-relaxed text-gray-700 dark:text-gray-300" {...props} />,
                      ul: ({node, ...props}) => <ul className="list-disc pl-6 mb-4 space-y-1 marker:text-blue-500" {...props} />,
                      li: ({node, ...props}) => <li className="pl-1 text-gray-700 dark:text-gray-300" {...props} />,
                      table: ({node, ...props}) => (
                        <div className="overflow-x-auto my-6 rounded-lg border border-gray-300 dark:border-gray-600 shadow-sm">
                          <table className="w-full text-sm text-left" {...props} />
                        </div>
                      ),
                      thead: ({node, ...props}) => <thead className="bg-gray-100 dark:bg-gray-700 text-gray-700 dark:text-gray-200 uppercase text-xs font-bold" {...props} />,
                      td: ({node, ...props}) => <td className="px-4 py-3 whitespace-pre-wrap leading-snug border-r last:border-r-0 border-gray-200 dark:border-gray-700 text-gray-700 dark:text-gray-300" {...props} />,
                    }}
                  >
                    {resultado}
                  </ReactMarkdown>
                ) : (
                  <div className="h-full flex flex-col items-center justify-center text-gray-400">
                    <Shield size={48} className="mb-4 opacity-20"/>
                    <p>Preencha o formulário e inicie a avaliação.</p>
                  </div>
                )}
              </div>
            </section>
          </main>
        </div>

        {/* --- MODAL DE DOCUMENTAÇÃO --- */}
        {showDoc && docData && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
            <div className="bg-white dark:bg-gray-900 rounded-2xl shadow-2xl max-w-2xl w-full max-h-[80vh] overflow-hidden flex flex-col border border-gray-200 dark:border-gray-800">
              <div className="flex items-center justify-between p-6 border-b dark:border-gray-800 bg-indigo-600 text-white">
                <h2 className="text-xl font-bold flex items-center gap-2"><Shield size={24}/> {docData.boas_vindas}</h2>
                <button onClick={() => setShowDoc(false)} className="hover:bg-white/20 p-1 rounded-full"><X size={24}/></button>
              </div>
              <div className="p-8 overflow-y-auto space-y-6 custom-scrollbar">
                <p className="text-gray-600 dark:text-gray-400 leading-relaxed text-lg">{docData.descricao}</p>
                <div className="space-y-4">
                  <h3 className="font-bold text-gray-800 dark:text-gray-200 text-lg">🚀 Como utilizar o Agente:</h3>
                  <div className="grid gap-3">
                    {docData.passos.map((passo: string, i: number) => (
                      <div key={i} className="flex gap-4 p-4 bg-gray-50 dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700">
                        <span className="flex-shrink-0 w-8 h-8 rounded-full bg-indigo-100 dark:bg-indigo-900 text-indigo-600 dark:text-indigo-300 flex items-center justify-center font-bold">{i+1}</span>
                        <p className="text-gray-700 dark:text-gray-300">{passo}</p>
                      </div>
                    ))}
                  </div>
                </div>
                <div className="flex flex-wrap gap-2 pt-4 border-t dark:border-gray-800">
                  {docData.frameworks.map((f: string) => (
                    <span key={f} className="px-3 py-1 bg-blue-100 dark:bg-blue-900/40 text-blue-700 dark:text-blue-300 text-xs font-bold rounded-full uppercase tracking-wider">{f}</span>
                  ))}
                </div>
                <div className="p-4 bg-amber-50 dark:bg-amber-900/20 border border-amber-100 dark:border-amber-800 rounded-lg">
                  <p className="text-amber-800 dark:text-amber-400 text-sm"><strong>💡 Dica:</strong> {docData.dica}</p>
                </div>
              </div>
              <div className="p-4 bg-gray-50 dark:bg-gray-800 text-center">
                <button onClick={() => setShowDoc(false)} className="px-6 py-2 bg-indigo-600 text-white rounded-lg font-bold hover:bg-indigo-700 transition-colors">Entendi, vamos começar!</button>
              </div>
            </div>
          </div>
        )}
      </div>
    </ThemeProvider>
  );
}