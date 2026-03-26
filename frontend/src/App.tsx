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

  // Estados da Aplicação
  const [nomeSolucao, setNomeSolucao] = useState("");
  const [autor, setAutor] = useState("");
  const [fontes, setFontes] = useState("");
  const [loading, setLoading] = useState(false);
  const [resultado, setResultado] = useState<string | null>(null);
  const [historico, setHistorico] = useState<any[]>([]);
  const [historicoAberto, setHistoricoAberto] = useState(true);
  const [chatMessages, setChatMessages] = useState<any[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);
  const [uploadedFiles, setUploadedFiles] = useState<any[]>([]);
  const [isDragging, setIsDragging] = useState(false);
  const [apiStatus, setApiStatus] = useState<"online" | "offline">("offline");
  const [showDoc, setShowDoc] = useState(false);
  const [docData, setDocData] = useState<any>(null);

  // Estados Login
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

  const handleManualLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginError("");
    const result = await signIn("credentials", {
      username: username.trim(),
      password: password.trim(),
      redirect: false,
    });
    if (result?.error) setLoginError("Usuário ou senha inválidos.");
    else if (result?.ok) window.location.href = "/"; 
  };

  const handleAvaliacao = async () => {
    if (!nomeSolucao.trim()) return alert("Preencha o Nome da Solução.");
    setLoading(true);
    try {
      const res = await axios.post(`${API_BASE}/avaliar_privacidade`, 
        { session_id: sessionId, nome_solucao: nomeSolucao, fontes: fontes.split("\n") },
        { headers: { 'Authorization': `Bearer ${(session as any)?.accessToken}` } }
      );
      setResultado(res.data?.resultado);
    } catch (err: any) {
      setResultado(`❌ Erro: ${err.message}`);
    } finally { setLoading(false); }
  };

  // 1. CARREGAMENTO
  if (status === "loading") {
    return (
      <div className="flex h-screen items-center justify-center bg-gray-50 dark:bg-gray-900">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600"></div>
      </div>
    );
  }

  // 2. TELA DE LOGIN
  if (status === "unauthenticated" || !session) {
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
              <input type="text" className="w-full p-2 border rounded-xl bg-transparent" value={username} onChange={e => setUsername(e.target.value)} required />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Senha</label>
              <input type="password" className="w-full p-2 border rounded-xl bg-transparent" value={password} onChange={e => setPassword(e.target.value)} required />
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

  // 3. TELA DO AGENTE (Dashboard Real)
  return (
    <ThemeProvider>
      <div className="flex min-h-screen bg-gray-50 dark:bg-gray-900">
        {/* Sidebar */}
        <aside className={`${historicoAberto ? "w-80" : "w-12"} bg-white dark:bg-gray-800 border-r transition-all overflow-hidden`}>
           <div className="p-4 flex items-center justify-between">
              {historicoAberto && <span className="font-bold">Histórico</span>}
              <button onClick={() => setHistoricoAberto(!historicoAberto)}><ChevronLeft /></button>
           </div>
        </aside>

        {/* Main */}
        <main className="flex-1 flex flex-col h-screen">
          <header className="p-4 border-b bg-white dark:bg-gray-800 flex justify-between items-center">
            <div className="flex items-center gap-2 font-bold"><Shield className="text-blue-600"/> Agente de Privacidade</div>
            <div className="flex items-center gap-4">
               <span className="text-sm">{session.user?.name}</span>
               <button onClick={() => signOut()} className="text-red-500"><LogOut size={20}/></button>
            </div>
          </header>

          <div className="flex-1 p-6 overflow-y-auto">
             <div className="max-w-4xl mx-auto space-y-6">
                <div className="bg-white dark:bg-gray-800 p-6 rounded-xl shadow-sm border">
                   <h2 className="text-lg font-bold mb-4">Nova Auditoria</h2>
                   <input className="w-full p-3 border rounded-lg mb-4 bg-transparent" placeholder="Nome da Solução..." value={nomeSolucao} onChange={e => setNomeSolucao(e.target.value)} />
                   <textarea className="w-full p-3 border rounded-lg mb-4 bg-transparent" rows={3} placeholder="Links das fontes..." value={fontes} onChange={e => setFontes(e.target.value)} />
                   <button onClick={handleAvaliacao} disabled={loading} className="w-full bg-blue-600 text-white py-3 rounded-lg font-bold">
                      {loading ? "Analisando..." : "Iniciar Auditoria"}
                   </button>
                </div>

                {resultado && (
                  <div className="bg-white dark:bg-gray-800 p-6 rounded-xl shadow-sm border">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{resultado}</ReactMarkdown>
                  </div>
                )}
             </div>
          </div>
        </main>
      </div>
    </ThemeProvider>
  );
}