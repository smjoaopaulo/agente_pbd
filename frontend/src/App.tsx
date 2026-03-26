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

  const handleLogout = () => {
    signOut({ callbackUrl: "/" });
  };

  const handleAvaliar = async () => {
    if (!nomeSolucao.trim() || !autor.trim()) return;
    setLoading(true);
    try {
      const response = await axios.post(`${API_BASE}/avaliar_privacidade`, {
        nome_solucao: nomeSolucao,
        autor: autor,
        fontes: fontes,
        session_id: sessionId,
      });
      setResultado(response.data.resultado);
      setHistorico((prev) => [...prev, {
        id: Date.now(),
        nome: nomeSolucao,
        autor: autor,
        resultado: response.data.resultado,
        timestamp: new Date().toISOString(),
      }]);
    } catch (error) {
      console.error("Erro ao avaliar:", error);
      setResultado("Erro ao processar a avaliação.");
    } finally {
      setLoading(false);
    }
  };

  const handleChat = async () => {
    if (!chatInput.trim()) return;
    setChatLoading(true);
    const userMessage = { role: "user", content: chatInput };
    setChatMessages((prev) => [...prev, userMessage]);
    setChatInput("");
    try {
      const response = await axios.post(`${API_BASE}/chat`, {
        message: chatInput,
        session_id: sessionId,
      });
      const botMessage = { role: "assistant", content: response.data.response };
      setChatMessages((prev) => [...prev, botMessage]);
    } catch (error) {
      console.error("Erro no chat:", error);
      const errorMessage = { role: "assistant", content: "Erro ao processar a mensagem." };
      setChatMessages((prev) => [...prev, errorMessage]);
    } finally {
      setChatLoading(false);
    }
  };

  const handleFileUpload = async (files: FileList) => {
    for (let i = 0; i < files.length; i++) {
      const file = files[i];
      const formData = new FormData();
      formData.append("file", file);
      try {
        const response = await axios.post(`${API_BASE}/upload`, formData, {
          headers: { "Content-Type": "multipart/form-data" },
        });
        setUploadedFiles((prev) => [...prev, { name: file.name, url: response.data.url }]);
      } catch (error) {
        console.error("Erro ao fazer upload:", error);
      }
    }
  };

  const handleDownload = () => {
    if (!resultado) return;
    const blob = new Blob([resultado], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "relatorio_privacidade.txt";
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleShowDoc = async (id: number) => {
    try {
      const item = historico.find((h) => h.id === id);
      if (!item) return;
      const response = await axios.post(`${API_BASE}/gerar_relatorio`, {
        nome_solucao: item.nome,
        autor: item.autor,
        resultado: item.resultado,
      });
      setDocData(response.data);
      setShowDoc(true);
    } catch (error) {
      console.error("Erro ao gerar relatório:", error);
    }
  };

  // Renderização
  if (status === "loading") return <div className="flex items-center justify-center h-screen">Carregando...</div>;

  if (!session) {
    return (
      <ThemeProvider>
        <div className="min-h-screen bg-gray-50 dark:bg-gray-900 flex items-center justify-center p-4">
          <div className="bg-white dark:bg-white rounded-lg shadow-lg p-8 w-full max-w-md">
            <div className="flex items-center justify-center mb-6">
              <Shield className="h-12 w-12 text-blue-600" />
              <h1 className="text-2xl font-bold text-gray-900 ml-2">Agente PBD</h1>
            </div>
            <form onSubmit={handleManualLogin} className="space-y-4">
              <div>
                <label htmlFor="username" className="block text-sm font-medium text-gray-700">Usuário</label>
                <input
                  id="username"
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-blue-500 focus:border-blue-500"
                  required
                />
              </div>
              <div>
                <label htmlFor="password" className="block text-sm font-medium text-gray-700">Senha</label>
                <input
                  id="password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-blue-500 focus:border-blue-500"
                  required
                />
              </div>
              {loginError && <p className="text-red-500 text-sm">{loginError}</p>}
              <button
                type="submit"
                className="w-full bg-blue-600 text-white py-2 px-4 rounded-md hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2"
              >
                Entrar
              </button>
            </form>
          </div>
        </div>
      </ThemeProvider>
    );
  }

  // 3. Se passou pelos dois acima, renderiza o Agente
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
                   <button onClick={handleAvaliar} disabled={loading} className="w-full bg-blue-600 text-white py-3 rounded-lg font-bold">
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