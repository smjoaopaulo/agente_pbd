"use client";

import React, { useMemo, useState, useEffect, createContext, useContext } from "react";
import axios from "axios";
import { signIn, signOut, useSession, SessionProvider } from "next-auth/react";
import {
  Shield, Moon, Sun, MessageSquare, History as HistoryIcon,
  Download, ChevronLeft, ChevronRight, Send, Upload, X,
  FileIcon, LogOut, User, Lock, LogIn
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const getApiBase = (): string => {
  if (import.meta.env.VITE_API_BASE) return import.meta.env.VITE_API_BASE as string;
  if (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1') return 'http://localhost:8000'; 
  return 'https://agentepbd-production.up.railway.app';
};

const API_BASE = getApiBase();

// --- Tipagens ---
type HistoryItem = {
  session_id: string;
  solucao: string;
  autor?: string;
  data?: string;
  resultado: string;
};

// --- Contexto de Tema ---
const ThemeContext = createContext<{ theme: "light" | "dark"; toggle: () => void } | null>(null);
const useTheme = () => {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme deve ser usado dentro de ThemeProvider");
  return ctx;
};

const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [theme, setTheme] = useState<"light" | "dark">("light");
  useEffect(() => {
    document.documentElement.classList.remove("light", "dark");
    document.documentElement.classList.add(theme);
  }, [theme]);
  return (
    <ThemeContext.Provider value={{ theme, toggle: () => setTheme((t) => (t === "light" ? "dark" : "light")) }}>
      {children}
    </ThemeContext.Provider>
  );
};

const ThemeToggle: React.FC = () => {
  const { theme, toggle } = useTheme();
  return (
    <button onClick={toggle} className="p-2 rounded-full hover:bg-gray-200 dark:hover:bg-gray-700">
      {theme === "light" ? <Moon className="w-5 h-5" /> : <Sun className="w-5 h-5 text-yellow-400" />}
    </button>
  );
};

// Componente Wrapper corrigido para evitar loops de redirecionamento em produção
export default function AppWrapper() {
  return (
    <SessionProvider refetchOnWindowFocus={false}>
      <App />
    </SessionProvider>
  );
}

function App(): JSX.Element {
  const { data: session, status } = useSession(); 
  const sessionId = useMemo(() => "sess_" + Math.random().toString(36).slice(2, 10), []);

  // --- Estados do Agente ---
  const [nomeSolucao, setNomeSolucao] = useState("");
  const [autor, setAutor] = useState("");
  const [fontes, setFontes] = useState("");
  const [loading, setLoading] = useState(false);
  const [resultado, setResultado] = useState<string | null>(null);
  const [historico, setHistorico] = useState<HistoryItem[]>([]);
  const [historicoAberto, setHistoricoAberto] = useState(true);
  const [chatMessages, setChatMessages] = useState<any[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);
  const [apiStatus, setApiStatus] = useState<"online" | "offline">("offline");

  // --- Estados de Login ---
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loginError, setLoginError] = useState("");

  useEffect(() => {
    if (session?.user?.name) setAutor(session.user.name);
  }, [session]);

  useEffect(() => {
    const check = async () => {
      try { await axios.get(`${API_BASE}/`); setApiStatus("online"); } 
      catch { setApiStatus("offline"); }
    };
    check();
    const id = setInterval(check, 10000);
    return () => clearInterval(id);
  }, []);

  // Função de Login Corrigida para Produção
  const handleManualLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginError("");
    try {
      const result = await signIn("credentials", {
        username: username.trim(),
        password: password.trim(),
        redirect: false,
      });

      if (result?.error) {
        setLoginError("Usuário ou senha inválidos.");
      } else if (result?.ok) {
        // Força o recarregamento total para garantir que os cookies sejam processados pelo browser
        window.location.href = "/"; 
      }
    } catch (err) {
      setLoginError("Erro na comunicação com o servidor.");
    }
  };

  const handleAvaliacao = async () => {
    if (!nomeSolucao.trim()) return alert("Preencha o Nome da Solução.");
    setLoading(true);
    try {
      const token = (session as any)?.accessToken;
      const res = await axios.post(`${API_BASE}/avaliar_privacidade`, 
        { session_id: sessionId, nome_solucao: nomeSolucao, fontes: fontes.split("\n").filter(Boolean) },
        { headers: { 'Authorization': `Bearer ${token}` } }
      );
      const md = res.data?.resultado || "Sem conteúdo.";
      setResultado(md);
      setHistorico(prev => [...prev, { session_id: sessionId, solucao: nomeSolucao, autor, data: new Date().toLocaleString(), resultado: md }]);
    } catch (err: any) {
      setResultado(`❌ Erro: ${err.response?.data?.detail || err.message}`);
    } finally { setLoading(false); }
  };

  const handleSendChat = async () => {
    if (!chatInput.trim()) return;
    const msg = chatInput.trim();
    setChatMessages(prev => [...prev, { role: "user", content: msg }]);
    setChatInput("");
    setChatLoading(true);
    try {
      const res = await axios.post(`${API_BASE}/chat`, 
        { session_id: sessionId, pergunta: msg, chat_history: [] },
        { headers: { 'Authorization': `Bearer ${(session as any)?.accessToken}` } }
      );
      setChatMessages(prev => [...prev, { role: "assistant", content: res.data?.resposta }]);
    } catch {
      setChatMessages(prev => [...prev, { role: "assistant", content: "Erro no chat." }]);
    } finally { setChatLoading(false); }
  };

  // --- Lógica de Renderização ---

  if (status === "loading") {
    return (
      <div className="flex h-screen items-center justify-center bg-gray-50 dark:bg-gray-900">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600"></div>
      </div>
    );
  }

  if (status === "unauthenticated" || !session) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-blue-50 to-indigo-100 dark:from-gray-900 dark:to-gray-800 p-4 text-gray-900 dark:text-gray-100">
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
                <input type="text" className="w-full pl-10 p-2 border rounded-xl bg-transparent dark:border-gray-700" value={username} onChange={e => setUsername(e.target.value)} required />
              </div>
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Senha</label>
              <div className="relative">
                <Lock className="absolute left-3 top-2.5 text-gray-400" size={18} />
                <input type="password" className="w-full pl-10 p-2 border rounded-xl bg-transparent dark:border-gray-700" value={password} onChange={e => setPassword(e.target.value)} required />
              </div>
            </div>
            {loginError && <p className="text-red-500 text-sm font-medium">{loginError}</p>}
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
      <div className="flex min-h-screen bg-gray-50 dark:bg-gray-900 text-gray-900 dark:text-gray-100">
        {/* Sidebar */}
        <aside className={`${historicoAberto ? "w-80" : "w-12"} bg-white dark:bg-gray-800 border-r border-gray-200 dark:border-gray-700 transition-all duration-300 flex flex-col`}>
          <div className="flex items-center justify-between px-4 py-3 border-b dark:border-gray-700">
            {historicoAberto && <div className="flex items-center gap-2 font-semibold"><HistoryIcon size={18}/> Histórico</div>}
            <button onClick={() => setHistoricoAberto(!historicoAberto)} className="p-1 hover:bg-gray-100 dark:hover:bg-gray-700 rounded">
              {historicoAberto ? <ChevronLeft size={20} /> : <ChevronRight size={20} />}
            </button>
          </div>
          {historicoAberto && (
            <div className="p-3 overflow-y-auto flex-1 space-y-2">
              {historico.slice().reverse().map((it, idx) => (
                <div key={idx} className="p-3 rounded bg-gray-50 dark:bg-gray-700 hover:shadow cursor-pointer" onClick={() => { setResultado(it.resultado); setNomeSolucao(it.solucao); }}>
                  <div className="font-medium text-sm">{it.solucao}</div>
                  <div className="text-xs text-gray-400">{it.data}</div>
                </div>
              ))}
            </div>
          )}
        </aside>

        {/* Main Content */}
        <div className="flex-1 flex flex-col h-screen overflow-hidden">
          <header className="flex items-center justify-between px-6 py-4 border-b bg-white dark:bg-gray-800 border-gray-200 dark:border-gray-700">
            <div className="flex items-center gap-3"><Shield className="w-8 h-8 text-blue-600" /><h1 className="text-xl font-bold">Auditor de Privacidade</h1></div>
            <div className="flex items-center gap-4">
              <div className="flex items-center gap-2">
                <div className={`w-2 h-2 rounded-full ${apiStatus === "online" ? "bg-green-500" : "bg-red-500"}`}></div>
                <span className="text-xs uppercase font-bold opacity-60">{apiStatus}</span>
              </div>
              <div className="h-6 w-px bg-gray-200 dark:bg-gray-700"></div>
              <div className="flex items-center gap-3">
                <span className="text-sm font-medium">{session.user?.name}</span>
                <button onClick={() => signOut()} className="p-2 text-gray-400 hover:text-red-500 transition-colors"><LogOut size={20} /></button>
              </div>
              <ThemeToggle />
            </div>
          </header>

          <main className="p-6 grid grid-cols-1 lg:grid-cols-2 gap-6 flex-1 overflow-hidden">
            {/* Coluna Esquerda: Inputs */}
            <section className="flex flex-col gap-4 overflow-y-auto pr-2 custom-scrollbar">
              <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border p-6 space-y-4 dark:border-gray-700">
                <h2 className="font-semibold text-lg border-b pb-2 dark:border-gray-700">Nova Auditoria</h2>
                <div className="space-y-3">
                   <input className="w-full p-2 border rounded-xl bg-transparent dark:border-gray-700" placeholder="Nome da Solução..." value={nomeSolucao} onChange={e=>setNomeSolucao(e.target.value)} />
                   <textarea className="w-full p-2 border rounded-xl bg-transparent dark:border-gray-700" rows={4} placeholder="Links das fontes (um por linha)..." value={fontes} onChange={e=>setFontes(e.target.value)} />
                </div>
                <button onClick={handleAvaliacao} disabled={loading} className="w-full bg-blue-600 hover:bg-blue-700 text-white py-3 rounded-xl font-bold disabled:opacity-50 transition-all">
                  {loading ? "Processando Evidências..." : "Iniciar Avaliação"}
                </button>
              </div>

              {/* Chat IA */}
              <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border p-6 flex-1 flex flex-col min-h-[350px] dark:border-gray-700">
                <h2 className="font-semibold mb-3 flex items-center gap-2"><MessageSquare size={20}/> Chat do Auditor</h2>
                <div className="flex-1 overflow-y-auto space-y-3 mb-3 p-3 bg-gray-50 dark:bg-gray-900 rounded-xl">
                  {chatMessages.map((m, i) => (
                    <div key={i} className={`p-3 rounded-2xl max-w-[85%] text-sm ${m.role==='user'?'ml-auto bg-blue-600 text-white':'bg-white dark:bg-gray-700 shadow-sm border dark:border-gray-600'}`}>
                      <ReactMarkdown>{m.content}</ReactMarkdown>
                    </div>
                  ))}
                </div>
                <div className="flex gap-2">
                  <input className="flex-1 p-2 border rounded-xl bg-transparent dark:border-gray-700" placeholder="Perguntar sobre o caso..." value={chatInput} onChange={e=>setChatInput(e.target.value)} onKeyDown={e=>e.key==='Enter' && handleSendChat()} />
                  <button onClick={handleSendChat} className="p-2 bg-blue-600 text-white rounded-xl hover:bg-blue-700"><Send size={18}/></button>
                </div>
              </div>
            </section>

            {/* Coluna Direita: Relatório */}
            <section className="bg-white dark:bg-gray-800 rounded-xl shadow-sm p-6 flex flex-col overflow-hidden border dark:border-gray-700">
              <div className="flex justify-between items-center mb-4 border-b pb-4 dark:border-gray-700">
                <h2 className="font-semibold text-lg">Relatório de Conformidade</h2>
                <div className="flex gap-2">
                  <button onClick={() => window.open(`${API_BASE}/download_relatorio?session_id=${sessionId}&format=pdf`)} disabled={!resultado} className="p-2 text-red-600 hover:bg-red-50 dark:hover:bg-red-900/20 rounded-lg disabled:opacity-30"><Download size={20}/></button>
                </div>
              </div>
              <div className="flex-1 overflow-y-auto rounded-xl p-4 bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 custom-scrollbar">
                {resultado ? (
                  <ReactMarkdown 
                    remarkPlugins={[remarkGfm]}
                    components={{
                      h1: (props) => <h1 className="text-xl font-bold mt-4 mb-2 text-blue-600 border-b pb-1 dark:border-gray-600" {...props} />,
                      h2: (props) => <h2 className="text-lg font-bold mt-4 mb-2 text-indigo-500" {...props} />,
                      table: (props) => <div className="overflow-x-auto my-4"><table className="w-full text-xs border-collapse border border-gray-300 dark:border-gray-600" {...props} /></div>,
                      th: (props) => <th className="border border-gray-300 dark:border-gray-600 p-2 bg-gray-100 dark:bg-gray-800 font-bold" {...props} />,
                      td: (props) => <td className="border border-gray-300 dark:border-gray-600 p-2" {...props} />,
                    }}
                  >
                    {resultado}
                  </ReactMarkdown>
                ) : (
                  <div className="h-full flex flex-col items-center justify-center text-gray-400 opacity-40">
                    <Shield size={64} className="mb-4" />
                    <p>Aguardando dados para auditoria...</p>
                  </div>
                )}
              </div>
            </section>
          </main>
        </div>
      </div>
    </ThemeProvider>
  );
}