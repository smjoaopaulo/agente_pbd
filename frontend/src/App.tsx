"use client";

import React, { useMemo, useState, useEffect, createContext, useContext } from "react";
import axios from "axios";
// Importações do NextAuth
import { signIn, signOut, useSession, SessionProvider } from "next-auth/react";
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
  LogOut,
  User,
  Lock,
  LogIn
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

// Componente Wrapper para fornecer a sessão
export default function AppWrapper() {
  return (
    <SessionProvider>
      <App />
    </SessionProvider>
  );
}

function App(): JSX.Element {
  const { data: session, status } = useSession(); 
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

  const [showDoc, setShowDoc] = useState(false);
  const [docData, setDocData] = useState<any>(null);

  // Estados para o formulário de login manual
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loginError, setLoginError] = useState("");

  useEffect(() => {
    if (session?.user?.name) {
      setAutor(session.user.name);
    }
  }, [session]);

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

  const handleManualLogin = async (e: React.FormEvent) => {
  e.preventDefault();
  setLoginError("");
  
  try {
    const result = await signIn("credentials", {
      username: username.trim(),
      password: password.trim(),
      redirect: false, // Importante: mantemos false para controlar o fluxo aqui
    });

    if (result?.error) {
      setLoginError("Usuário ou senha inválidos.");
    } else if (result?.ok) {
      // Forçamos o redirecionamento para a própria home para limpar o estado
      // e garantir que o NextAuth processe os cookies de sessão
      window.location.href = "/"; 
    }
  } catch (err) {
    setLoginError("Erro ao tentar conectar ao servidor de autenticação.");
  }
};

  const fetchAjuda = async () => {
    try {
      const res = await axios.get(`${API_BASE}/ajuda`);
      setDocData(res.data);
      setShowDoc(true);
    } catch (err) {
      console.error("Erro ajuda:", err);
      alert("Erro ao carregar documentação.");
    }
  };

  const handleFileSelect = (files: FileList | null) => {
    if (!files) return;
    const allowedTypes = ['.pdf', '.doc', '.docx', '.txt'];
    const maxSize = 10 * 1024 * 1024;
    const newFiles: UploadedFile[] = [];
    Array.from(files).forEach(file => {
      const ext = '.' + file.name.split('.').pop()?.toLowerCase();
      if (!allowedTypes.includes(ext)) return;
      if (file.size > maxSize) return;
      newFiles.push({ file, name: file.name, size: file.size, type: file.type });
    });
    setUploadedFiles(prev => [...prev, ...newFiles]);
  };

  const uploadFilesToServer = async () => {
    if (uploadedFiles.length === 0) return;
    const formData = new FormData();
    uploadedFiles.forEach(uf => formData.append('file', uf.file));
    try {
      await axios.post(`${API_BASE}/upload_and_analyze/${sessionId}`, formData, {
        headers: { 
          'Content-Type': 'multipart/form-data',
          'Authorization': `Bearer ${(session as any)?.accessToken}` 
        }
      });
    } catch (error) {
      console.error('Erro upload:', error);
    }
  };

  const handleAvaliacao = async () => {
    if (!nomeSolucao.trim()) return alert("Preencha o Nome da Solução.");
    const temLinks = fontes.trim().length > 0;
    const temArquivos = uploadedFiles.length > 0;
    if (!temLinks && !temArquivos) return alert("Forneça links ou arquivos.");

    let fontesArr = fontes.split("\n").map((f) => f.trim()).filter(Boolean);
    if (fontesArr.length === 0 && temArquivos) fontesArr = ["(Arquivos anexados)"];

    setLoading(true);
    try {
      if (uploadedFiles.length > 0) await uploadFilesToServer();
      const res = await axios.post(
        `${API_BASE}/avaliar_privacidade`,
        { session_id: sessionId, nome_solucao: nomeSolucao, fontes: fontesArr },
        { 
          headers: { 'Authorization': `Bearer ${(session as any)?.accessToken}` },
          timeout: 300000 
        }
      );
      setResultado(res.data?.resultado);
      setHistorico((h) => [...h, {
        session_id: sessionId,
        solucao: nomeSolucao,
        autor,
        data: new Date().toLocaleString(),
        resultado: res.data?.resultado,
      }]);
    } catch (err: any) {
      setResultado(`❌ Erro: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleSendChat = async () => {
    if (!chatInput.trim()) return;
    setChatMessages((m) => [...m, { role: "user", content: chatInput.trim() }]);
    const texto = chatInput.trim();
    setChatInput("");
    setChatLoading(true);
    try {
      const res = await axios.post(`${API_BASE}/chat`, 
        { session_id: sessionId, pergunta: texto, chat_history: [] },
        { headers: { 'Authorization': `Bearer ${(session as any)?.accessToken}` } }
      );
      setChatMessages((m) => [...m, { role: "assistant", content: res.data?.resposta }]);
    } catch (err) {
      setChatMessages((m) => [...m, { role: "assistant", content: "Erro no chat." }]);
    } finally {
      setChatLoading(false);
    }
  };

  // --- Tela de Login Manual ---
  if (status === "loading") {
    return <div className="flex h-screen items-center justify-center bg-gray-50 dark:bg-gray-900"><div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600"></div></div>;
  }

  if (!session) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-blue-50 to-indigo-100 dark:from-gray-900 dark:to-gray-800 p-4">
        <div className="bg-white dark:bg-gray-900 p-8 rounded-2xl shadow-2xl w-full max-w-md border border-gray-100 dark:border-gray-800">
          <div className="text-center mb-8">
            <Shield className="w-16 h-16 text-blue-600 mx-auto mb-4" />
            <h1 className="text-2xl font-bold">Acesso ao Agente</h1>
            <p className="text-gray-500 dark:text-gray-400">Entre com suas credenciais de auditor.</p>
          </div>
          <form onSubmit={handleManualLogin} className="space-y-4">
            <div>
              <label className="block text-sm font-medium mb-1">Usuário</label>
              <div className="relative">
                <User className="absolute left-3 top-2.5 text-gray-400" size={18} />
                <input 
                  type="text" 
                  className="w-full pl-10 p-2 border rounded-xl bg-transparent dark:border-gray-700" 
                  value={username} 
                  onChange={(e) => setUsername(e.target.value)} 
                  required 
                />
              </div>
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Senha</label>
              <div className="relative">
                <Lock className="absolute left-3 top-2.5 text-gray-400" size={18} />
                <input 
                  type="password" 
                  className="w-full pl-10 p-2 border rounded-xl bg-transparent dark:border-gray-700" 
                  value={password} 
                  onChange={(e) => setPassword(e.target.value)} 
                  required 
                />
              </div>
            </div>
            {loginError && <p className="text-red-500 text-sm">{loginError}</p>}
            <button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white font-bold py-3 rounded-xl transition-all flex items-center justify-center gap-2">
              <LogIn size={20} /> Entrar no Sistema
            </button>
          </form>
        </div>
      </div>
    );
  }

  return (
    <ThemeProvider>
      <div className="flex min-h-screen bg-gradient-to-br from-gray-50 to-indigo-100 dark:from-gray-900 dark:to-gray-800 text-gray-900 dark:text-gray-100">
        <aside className={`${historicoAberto ? "w-80" : "w-12"} bg-white dark:bg-gray-900 border-r border-gray-200 dark:border-gray-800 transition-all duration-300 flex flex-col`}>
          <div className="flex items-center justify-between px-4 py-3 border-b dark:border-gray-800">
            {historicoAberto && <div className="flex items-center gap-2 font-semibold"><HistoryIcon className="w-5 h-5"/> Histórico</div>}
            <button onClick={() => setHistoricoAberto(!historicoAberto)} className="p-1 hover:bg-gray-100 dark:hover:bg-gray-800 rounded">
              {historicoAberto ? <ChevronLeft size={20} /> : <ChevronRight size={20} />}
            </button>
          </div>
          {historicoAberto && (
            <div className="p-3 overflow-y-auto flex-1 space-y-2">
              {historico.slice().reverse().map((it, idx) => (
                <div key={idx} className="p-3 rounded bg-gray-50 dark:bg-gray-800 hover:shadow cursor-pointer" onClick={() => { setResultado(it.resultado); setNomeSolucao(it.solucao); }}>
                  <div className="font-medium text-sm">{it.solucao}</div>
                  <div className="text-xs text-gray-400">{it.data}</div>
                </div>
              ))}
            </div>
          )}
        </aside>

        <div className="flex-1 flex flex-col h-screen overflow-hidden">
          <header className="flex items-center justify-between px-6 py-4 border-b bg-white/80 dark:bg-gray-900/80 backdrop-blur border-gray-200 dark:border-gray-800">
            <div className="flex items-center gap-3"><Shield className="w-8 h-8 text-blue-600" /><h1 className="text-xl font-bold">Avaliação de IA & Privacidade</h1></div>
            <div className="flex items-center gap-3">
              <button onClick={fetchAjuda} className="flex items-center gap-2 text-sm font-medium px-3 py-1.5 rounded-lg bg-indigo-50 dark:bg-indigo-900/30 text-indigo-600 dark:text-indigo-300 hover:bg-indigo-100 border border-indigo-200 dark:border-indigo-800">
                <FileIcon size={16} /> Documentação
              </button>
              <span className={`text-xs px-2 py-1 rounded-full ${apiStatus==="online"?"bg-green-100 text-green-800":"bg-red-100 text-red-800"}`}>{apiStatus === "online" ? "Online" : "Offline"}</span>
              <div className="h-6 w-px bg-gray-200 dark:bg-gray-700 mx-2"></div>
              <div className="flex items-center gap-2 mr-2">
                <User className="w-8 h-8 p-1 rounded-full bg-gray-100 dark:bg-gray-800" />
                <span className="text-sm font-medium hidden md:block">{session.user?.name}</span>
                <button onClick={() => signOut()} className="p-2 text-gray-500 hover:text-red-500 rounded-full" title="Sair"><LogOut size={20} /></button>
              </div>
              <ThemeToggle />
            </div>
          </header>

          <main className="p-6 grid grid-cols-1 lg:grid-cols-2 gap-6 flex-1 overflow-hidden">
            <section className="flex flex-col gap-4 overflow-y-auto pr-2 custom-scrollbar">
              <div className="bg-white dark:bg-gray-900 rounded-xl shadow p-6 space-y-4">
                <h2 className="font-semibold text-lg">Nova Avaliação</h2>
                <input className="w-full p-2 border rounded-xl bg-transparent dark:border-gray-700" placeholder="Nome da Solução" value={nomeSolucao} onChange={e=>setNomeSolucao(e.target.value)} />
                <input className="w-full p-2 border rounded-xl bg-transparent dark:border-gray-700" placeholder="Autor" value={autor} onChange={e=>setAutor(e.target.value)} />
                <textarea className="w-full p-2 border rounded-xl bg-transparent dark:border-gray-700" rows={4} placeholder="Links das fontes..." value={fontes} onChange={e=>setFontes(e.target.value)} />
                <div onDrop={(e)=>{e.preventDefault(); setIsDragging(false); handleFileSelect(e.dataTransfer.files)}} onDragOver={e=>{e.preventDefault(); setIsDragging(true)}} onDragLeave={()=>setIsDragging(false)} className={`border-2 border-dashed rounded-lg p-6 text-center ${isDragging ? 'border-blue-500 bg-blue-50' : 'border-gray-300 dark:border-gray-700'}`}>
                  <input id="file-up" type="file" multiple accept=".pdf,.doc,.docx,.txt" className="hidden" onChange={e=>handleFileSelect(e.target.files)} />
                  <label htmlFor="file-up" className="cursor-pointer flex flex-col items-center gap-2"><Upload className="text-gray-400"/><span className="text-sm text-gray-500">Arraste PDFs ou DOCX aqui</span></label>
                </div>
                {uploadedFiles.map((f, i) => (
                  <div key={i} className="flex justify-between items-center text-sm bg-gray-50 dark:bg-gray-800 p-2 rounded-lg">
                    <span className="truncate max-w-[200px]">{f.name}</span>
                    <button onClick={()=>setUploadedFiles(prev=>prev.filter((_,idx)=>idx!==i))} className="text-gray-500 hover:text-red-500"><X size={14}/></button>
                  </div>
                ))}
                <button onClick={handleAvaliacao} disabled={loading} className="w-full bg-blue-600 hover:bg-blue-700 text-white py-3 rounded-xl font-bold disabled:opacity-50">{loading ? "Processando..." : "Iniciar Avaliação"}</button>
              </div>

              <div className="bg-white dark:bg-gray-900 rounded-xl shadow p-6 flex-1 flex flex-col min-h-[300px]">
                <h2 className="font-semibold mb-3 flex gap-2"><MessageSquare size={20}/> Chat do Auditor</h2>
                <div className="flex-1 overflow-y-auto space-y-3 mb-3 p-2 bg-gray-50 dark:bg-gray-800 rounded-lg">
                  {chatMessages.map((m, i) => (
                    <div key={i} className={`p-2 rounded-xl max-w-[85%] text-sm ${m.role==='user'?'ml-auto bg-blue-600 text-white':'bg-white dark:bg-gray-700 shadow-sm'}`}><ReactMarkdown>{m.content}</ReactMarkdown></div>
                  ))}
                  {chatLoading && <div className="text-xs text-gray-500 animate-pulse">Analisando evidências...</div>}
                </div>
                <div className="flex gap-2">
                  <input className="flex-1 p-2 border rounded-xl bg-transparent dark:border-gray-700" placeholder="Perguntar sobre o relatório..." value={chatInput} onChange={e=>setChatInput(e.target.value)} onKeyDown={e=>e.key==='Enter' && handleSendChat()} />
                  <button onClick={handleSendChat} className="p-2 bg-blue-600 text-white rounded-xl"><Send size={18}/></button>
                </div>
              </div>
            </section>

            <section className="bg-white dark:bg-gray-900 rounded-xl shadow p-6 flex flex-col overflow-hidden h-full border dark:border-gray-800">
              <div className="flex justify-between items-center mb-4">
                <h2 className="font-semibold text-lg">Resultado da Auditoria</h2>
                <div className="flex gap-2">
                  <button onClick={() => window.open(`${API_BASE}/download_relatorio?session_id=${sessionId}&format=pdf`)} disabled={!resultado} className="flex items-center gap-1 text-xs font-bold text-red-600 bg-red-50 dark:bg-red-900/20 px-2 py-1 rounded">PDF</button>
                  <button onClick={() => window.open(`${API_BASE}/download_relatorio?session_id=${sessionId}&format=docx`)} disabled={!resultado} className="flex items-center gap-1 text-xs font-bold text-blue-600 bg-blue-50 dark:bg-blue-900/20 px-2 py-1 rounded">DOCX</button>
                </div>
              </div>
              <div className="flex-1 overflow-y-auto rounded-xl p-4 bg-gray-50 dark:bg-gray-800 border dark:border-gray-700">
                {resultado ? (
                  <ReactMarkdown remarkPlugins={[remarkGfm]} components={{
                    h1: (props) => <h1 className="text-xl font-bold mt-4 mb-2 border-b pb-1 text-blue-600" {...props} />,
                    table: (props) => <div className="overflow-x-auto my-4"><table className="w-full text-xs border-collapse border border-gray-300" {...props} /></div>,
                    th: (props) => <th className="border border-gray-300 p-2 bg-gray-100 dark:bg-gray-700" {...props} />,
                    td: (props) => <td className="border border-gray-300 p-2" {...props} />,
                  }}>{resultado}</ReactMarkdown>
                ) : (
                  <div className="h-full flex flex-col items-center justify-center text-gray-400"><Shield size={48} className="mb-4 opacity-20"/><p>Aguardando início da avaliação...</p></div>
                )}
              </div>
            </section>
          </main>
        </div>

        {/* Modal de Documentação */}
        {showDoc && docData && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm">
            <div className="bg-white dark:bg-gray-900 rounded-2xl shadow-2xl max-w-2xl w-full border dark:border-gray-800 overflow-hidden">
              <div className="p-6 border-b dark:border-gray-800 flex justify-between items-center bg-blue-600 text-white">
                <h2 className="text-xl font-bold flex items-center gap-2"><Shield size={24}/> {docData.boas_vindas}</h2>
                <button onClick={() => setShowDoc(false)}><X size={24}/></button>
              </div>
              <div className="p-6 space-y-4 max-h-[70vh] overflow-y-auto">
                <p className="text-gray-600 dark:text-gray-400">{docData.descricao}</p>
                <div className="grid gap-3">
                  {docData.passos.map((p: string, i: number) => (
                    <div key={i} className="flex gap-3 p-3 bg-gray-50 dark:bg-gray-800 rounded-xl border dark:border-gray-700">
                      <span className="font-bold text-blue-600">{i+1}</span><p className="text-sm">{p}</p>
                    </div>
                  ))}
                </div>
                <div className="p-3 bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded-xl text-xs">
                  <strong>💡 Dica:</strong> {docData.dica}
                </div>
              </div>
              <div className="p-4 bg-gray-50 dark:bg-gray-800 text-center">
                <button onClick={() => setShowDoc(false)} className="px-8 py-2 bg-blue-600 text-white rounded-xl font-bold">Fechar</button>
              </div>
            </div>
          </div>
        )}
      </div>
    </ThemeProvider>
  );
}