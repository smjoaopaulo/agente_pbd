"use client";

import React, { useMemo, useState, useEffect, createContext, useContext } from "react";
import axios from "axios";
import { signIn, signOut, useSession, SessionProvider } from "next-auth/react";
import {
  Shield, Moon, Sun, MessageSquare, History as HistoryIcon,
  Download, ChevronLeft, ChevronRight, Send, LogOut, User, Lock, LogIn
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

// 1. Garantir que a API aponta sempre para o Production no Railway
const getApiBase = (): string => {
  if (import.meta.env.VITE_API_BASE) return import.meta.env.VITE_API_BASE as string;
  return 'https://agentepbd-production.up.railway.app';
};

const API_BASE = getApiBase();

// --- Contextos de Interface ---
const ThemeContext = createContext<{ theme: "light" | "dark"; toggle: () => void } | null>(null);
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

// 2. Wrapper com basePath - ESSENCIAL PARA RESOLVER O ERRO 404
export default function AppWrapper() {
  return (
    <SessionProvider basePath="/api/auth" refetchOnWindowFocus={false}>
      <App />
    </SessionProvider>
  );
}

function App(): JSX.Element {
  const { data: session, status } = useSession(); 
  const sessionId = useMemo(() => "sess_" + Math.random().toString(36).slice(2, 10), []);

  // Estados
  const [nomeSolucao, setNomeSolucao] = useState("");
  const [fontes, setFontes] = useState("");
  const [loading, setLoading] = useState(false);
  const [resultado, setResultado] = useState<string | null>(null);
  const [historico, setHistorico] = useState<any[]>([]);
  const [chatMessages, setChatMessages] = useState<any[]>([]);
  const [chatInput, setChatInput] = useState("");
  
  // Login
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loginError, setLoginError] = useState("");

  // 3. Função de Login Otimizada para o Railway
  const handleManualLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginError("");
    try {
      const result = await signIn("credentials", {
        username: username.trim(),
        password: password.trim(),
        redirect: false, // Tratamos o redirecionamento manualmente para evitar loops
      });

      if (result?.error) {
        setLoginError("Credenciais inválidas para o Auditor.");
      } else {
        // Recarrega a página para validar o cookie no domínio .up.railway.app
        window.location.href = "/"; 
      }
    } catch (err) {
      setLoginError("Erro de ligação ao serviço de autenticação.");
    }
  };

  // Renderização de Loading
  if (status === "loading") {
    return (
      <div className="flex h-screen items-center justify-center bg-gray-50 dark:bg-gray-900">
        <div className="animate-spin rounded-full h-10 w-10 border-t-2 border-blue-600"></div>
      </div>
    );
  }

  // 4. Tela de Login Condicional
  if (status === "unauthenticated" || !session) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-gray-100 dark:bg-gray-950 p-4">
        <div className="bg-white dark:bg-gray-900 p-8 rounded-3xl shadow-2xl w-full max-w-md border dark:border-gray-800">
          <div className="text-center mb-8">
            <Shield className="w-14 h-14 text-blue-600 mx-auto mb-4" />
            <h1 className="text-2xl font-bold tracking-tight">Agente de Privacidade</h1>
            <p className="text-gray-500 text-sm mt-2">Área Restrita a Auditores</p>
          </div>
          <form onSubmit={handleManualLogin} className="space-y-5">
            <div>
              <label className="block text-xs font-semibold uppercase ml-1 mb-1 opacity-70">Utilizador</label>
              <div className="relative">
                <User className="absolute left-3 top-3 text-gray-400" size={18} />
                <input className="w-full pl-10 p-3 bg-gray-50 dark:bg-gray-800 border rounded-2xl focus:ring-2 ring-blue-500 outline-none transition-all" 
                       value={username} onChange={e => setUsername(e.target.value)} required />
              </div>
            </div>
            <div>
              <label className="block text-xs font-semibold uppercase ml-1 mb-1 opacity-70">Palavra-passe</label>
              <div className="relative">
                <Lock className="absolute left-3 top-3 text-gray-400" size={18} />
                <input className="w-full pl-10 p-3 bg-gray-50 dark:bg-gray-800 border rounded-2xl focus:ring-2 ring-blue-500 outline-none transition-all" 
                       type="password" value={password} onChange={e => setPassword(e.target.value)} required />
              </div>
            </div>
            {loginError && <p className="text-red-500 text-xs font-bold bg-red-50 dark:bg-red-900/20 p-2 rounded-lg">{loginError}</p>}
            <button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white py-4 rounded-2xl font-bold shadow-lg shadow-blue-500/30 flex items-center justify-center gap-2 transition-transform active:scale-95">
              <LogIn size={20} /> Aceder ao Sistema
            </button>
          </form>
        </div>
      </div>
    );
  }

  // 5. Interface do Dashboard (Apenas se autenticado)
  return (
    <ThemeProvider>
      <div className="flex h-screen bg-gray-50 dark:bg-gray-900 transition-colors duration-300">
        {/* O conteúdo do seu Dashboard (Sidebar, Header, Main) entra aqui */}
        <header className="fixed top-0 w-full bg-white dark:bg-gray-800 border-b dark:border-gray-700 p-4 flex justify-between items-center z-50">
            <div className="flex items-center gap-2 font-black text-blue-600"><Shield/> AUDITOR PBD</div>
            <div className="flex items-center gap-4">
                <span className="text-sm font-medium opacity-70">{session.user?.name}</span>
                <button onClick={() => signOut({ callbackUrl: '/' })} className="text-gray-400 hover:text-red-500 transition-colors"><LogOut size={20}/></button>
            </div>
        </header>
        {/* ... restante do código do Dashboard ... */}
      </div>
    </ThemeProvider>
  );
}