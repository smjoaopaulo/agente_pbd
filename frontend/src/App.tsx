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
  return `http://${window.location.hostname}:8000`;
};

const API_BASE = getApiBase();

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
      {theme === "light" ? (
        <Moon className="w-5 h-5" />
      ) : (
        <Sun className="w-5 h-5 text-yellow-400" />
      )}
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

  // Upload de arquivos
  const handleFileSelect = (files: FileList | null) => {
    if (!files) return;
    
    const allowedTypes = ['.pdf', '.doc', '.docx', '.txt'];
    const maxSize = 10 * 1024 * 1024; // 10MB
    
    const newFiles: UploadedFile[] = [];
    
    Array.from(files).forEach(file => {
      const ext = '.' + file.name.split('.').pop()?.toLowerCase();
      
      if (!allowedTypes.includes(ext)) {
        alert(`Arquivo ${file.name} não é permitido. Use: PDF, DOC, DOCX ou TXT`);
        return;
      }
      
      if (file.size > maxSize) {
        alert(`Arquivo ${file.name} excede 10MB`);
        return;
      }
      
      newFiles.push({
        file,
        name: file.name,
        size: file.size,
        type: file.type
      });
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
    uploadedFiles.forEach(uf => {
      formData.append('files', uf.file);
    });
    
    try {
      await axios.post(
        `${API_BASE}/upload_and_analyze/${sessionId}`,
        formData,
        {
          headers: { 'Content-Type': 'multipart/form-data' }
        }
      );
      console.log('Arquivos enviados com sucesso');
    } catch (error) {
      console.error('Erro ao enviar arquivos:', error);
      alert('Erro ao enviar arquivos. Veja o console para detalhes.');
    }
  };

  const handleAvaliacao = async () => {
    if (!nomeSolucao.trim() || !fontes.trim()) {
      alert("Preencha Nome da Solução e pelo menos uma Fonte.");
      return;
    }

    let fontesArr = fontes.split("\n").map((f) => f.trim()).filter(Boolean);

    fontesArr = fontesArr.map((fonte) => {
      const f = fonte.toLowerCase();
      if (f.includes(".") && !f.startsWith("http://") && !f.startsWith("https://")) {
        return `https://${f}`;
      }
      return f;
    });

    setLoading(true);
    setResultado("⏳ Avaliando...");
    setUsandoBackup(false);
    setFontesFalharam([]);

    try {
      // Upload de arquivos se houver
      if (uploadedFiles.length > 0) {
        await uploadFilesToServer();
      }

      const res = await axios.post(
        `${API_BASE}/avaliar_privacidade`,
        {
          session_id: sessionId,
          nome_solucao: nomeSolucao,
          fontes: fontesArr,
        },
        { timeout: 120_000 }
      );

      const md = res.data?.resultado ?? "Sem conteúdo retornado.";
      setResultado(md);
      setUsandoBackup(res.data?.usando_backup || false);
      setFontesFalharam(res.data?.fontes_falharam || []);

      const item: HistoryItem = {
        session_id: sessionId,
        solucao: nomeSolucao,
        autor: autor || undefined,
        data: new Date().toLocaleString(),
        resultado: md,
        usando_backup: res.data?.usando_backup,
        fontes_falharam: res.data?.fontes_falharam,
      };
      setHistorico((h) => [...h, item]);

      setNomeSolucao("");
      setAutor("");
      setFontes("");
      setUploadedFiles([]);
      setChatMessages([]);
    } catch (err: any) {
      console.error("Erro /avaliar_privacidade:", err);
      const msg = err?.response?.data?.detail || err?.message || String(err);
      setResultado(`❌ Erro: ${msg}`);
    } finally {
      setLoading(false);
    }
  };

  const handleSendChat = async () => {
    if (!chatInput.trim()) return;
    if (!resultado) {
      alert("Realize uma avaliação primeiro antes de usar o chat.");
      return;
    }
    
    const userMsg: ChatMessage = { role: "user", content: chatInput.trim() };
    setChatMessages((m) => [...m, userMsg]);
    const texto = chatInput.trim();
    setChatInput("");
    setChatLoading(true);

    try {
      const res = await axios.post(`${API_BASE}/chat`, {
        session_id: sessionId,
        pergunta: texto, // ← CORREÇÃO: era 'mensagem', deve ser 'pergunta'
      });
      const botResposta = res.data?.resposta ?? "Sem resposta.";
      const botMsg: ChatMessage = { role: "assistant", content: botResposta };
      setChatMessages((m) => [...m, botMsg]);
      // Se quiser exibir fontes, pode acessar res.data.fontes
    } catch (err: any) {
      console.error("Erro /chat:", err);
      const errMsg = err?.response?.data?.detail || err?.message || String(err);
      setChatMessages((m) => [
        ...m,
        { role: "assistant", content: `❌ Erro: ${errMsg}` },
      ]);
    } finally {
      setChatLoading(false);
    }
  };

  const baixarPDF = () => {
  window.open(
    `${API_BASE}/download_relatorio?session_id=${encodeURIComponent(sessionId)}`,
    "_blank"
    );
  };

  const baixarDOCX = () => {
    window.open(
      `${API_BASE}/download_docx?session_id=${encodeURIComponent(sessionId)}`,
      "_blank"
    );
  };

  const carregarHistoricoItem = (item: HistoryItem) => {
    setResultado(item.resultado);
    setNomeSolucao(item.solucao);
    setUsandoBackup(item.usando_backup || false);
    setFontesFalharam(item.fontes_falharam || []);
  };

  const formatFileSize = (bytes: number): string => {
    if (bytes < 1024) return bytes + ' B';
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
    return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
  };

  return (
    <ThemeProvider>
      <div className="flex min-h-screen bg-gradient-to-br from-gray-50 to-indigo-100 dark:from-gray-900 dark:to-gray-800 text-gray-900 dark:text-gray-100">
        {/* Sidebar */}
        <aside
          className={`${
            historicoAberto ? "w-80" : "w-12"
          } bg-white dark:bg-gray-900 border-r border-gray-200 dark:border-gray-800 transition-all duration-300 flex flex-col`}
        >
          <div className="flex items-center justify-between px-4 py-3 border-b border-gray-100 dark:border-gray-800">
            {historicoAberto ? (
              <div className="flex items-center gap-3">
                <HistoryIcon className="w-5 h-5" />
                <h3 className="font-semibold">Histórico</h3>
              </div>
            ) : (
              <div />
            )}
            <button
              type="button"
              className="p-1 rounded hover:bg-gray-100 dark:hover:bg-gray-800"
              onClick={() => setHistoricoAberto((v) => !v)}
              aria-label="Alternar histórico"
            >
              {historicoAberto ? (
                <ChevronLeft className="w-5 h-5" />
              ) : (
                <ChevronRight className="w-5 h-5" />
              )}
            </button>
          </div>

          {historicoAberto && (
            <div className="p-3 overflow-y-auto flex-1 space-y-2">
              {historico.length === 0 ? (
                <p className="text-sm text-gray-500 dark:text-gray-400">
                  Nenhuma avaliação.
                </p>
              ) : (
                historico
                  .slice()
                  .reverse()
                  .map((it, idx) => (
                    <div
                      key={idx}
                      className="p-3 rounded-lg bg-gray-50 dark:bg-gray-800 cursor-pointer hover:shadow"
                      onClick={() => carregarHistoricoItem(it)}
                    >
                      <div className="font-medium text-sm">{it.solucao}</div>
                      <div className="text-xs text-gray-500 dark:text-gray-400">
                        Autor: {it.autor ?? "—"}
                      </div>
                      <div className="text-xs text-gray-400 mt-1">{it.data}</div>
                    </div>
                  ))
              )}
            </div>
          )}
        </aside>

        {/* Main */}
        <div className="flex-1 flex flex-col">
          <header className="flex items-center justify-between px-6 py-4 border-b border-gray-200 dark:border-gray-800">
            <div className="flex items-center gap-3">
              <Shield className="w-8 h-8 text-blue-600" />
              <div>
                <h1 className="text-2xl font-bold">Avaliação de Soluções de IA</h1>
                <p className="text-sm text-gray-600 dark:text-gray-400">
                  Privacy by Design & Frameworks de Conformidade
                </p>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <div
                className={`text-sm px-3 py-1 rounded-full ${
                  apiStatus === "online"
                    ? "bg-green-100 text-green-800"
                    : "bg-red-100 text-red-800"
                }`}
              >
                {apiStatus === "online" ? "API Online" : "API Offline"}
              </div>
              <ThemeToggle />
            </div>
          </header>

          <main className="p-6 grid grid-cols-1 lg:grid-cols-2 gap-6 flex-1 overflow-y-auto">
            <section className="bg-white dark:bg-gray-900 rounded-2xl shadow p-6 space-y-4">
              <h2 className="text-lg font-semibold">Formulário de Avaliação</h2>
              <input
                placeholder="Nome da Solução"
                value={nomeSolucao}
                onChange={(e) => setNomeSolucao(e.target.value)}
                className="w-full rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 px-3 py-2"
              />
              <input
                placeholder="Autor da Avaliação (opcional)"
                value={autor}
                onChange={(e) => setAutor(e.target.value)}
                className="w-full rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 px-3 py-2"
              />
              <textarea
                placeholder="Fontes (uma por linha)"
                value={fontes}
                onChange={(e) => setFontes(e.target.value)}
                rows={5}
                className="w-full rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 px-3 py-2"
              />

              {/* Upload de Documentos */}
              <div
                onDrop={handleDrop}
                onDragOver={(e) => { e.preventDefault(); setIsDragging(true); }}
                onDragLeave={() => setIsDragging(false)}
                className={`border-dashed border-2 rounded-lg p-4 text-center transition-colors ${
                  isDragging
                    ? 'border-blue-500 bg-blue-50 dark:bg-blue-900/20'
                    : 'border-gray-200 dark:border-gray-800'
                }`}
              >
                <input
                  type="file"
                  id="file-upload"
                  multiple
                  accept=".pdf,.doc,.docx,.txt"
                  onChange={(e) => handleFileSelect(e.target.files)}
                  className="hidden"
                />
                <label htmlFor="file-upload" className="cursor-pointer">
                  <Upload className="mx-auto h-6 w-6 text-gray-400 mb-2" />
                  <div className="text-sm text-gray-500 dark:text-gray-400">
                    Arraste arquivos ou clique para selecionar
                  </div>
                  <div className="text-xs text-gray-400 mt-1">
                    PDF, DOC, DOCX, TXT (máx. 10MB)
                  </div>
                </label>
              </div>

              {/* Lista de arquivos */}
              {uploadedFiles.length > 0 && (
                <div className="space-y-2">
                  <h3 className="text-sm font-medium">Arquivos selecionados:</h3>
                  {uploadedFiles.map((file, idx) => (
                    <div
                      key={idx}
                      className="flex items-center justify-between p-2 bg-gray-50 dark:bg-gray-800 rounded"
                    >
                      <div className="flex items-center gap-2">
                        <FileIcon className="w-4 h-4 text-blue-600" />
                        <span className="text-sm">{file.name}</span>
                        <span className="text-xs text-gray-500">
                          ({formatFileSize(file.size)})
                        </span>
                      </div>
                      <button
                        onClick={() => removeFile(idx)}
                        className="p-1 hover:bg-gray-200 dark:hover:bg-gray-700 rounded"
                      >
                        <X className="w-4 h-4" />
                      </button>
                    </div>
                  ))}
                </div>
              )}

              <button
                onClick={handleAvaliacao}
                disabled={loading}
                className="w-full bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white py-2 rounded-lg font-medium"
              >
                {loading ? "Processando..." : "Iniciar Avaliação"}
              </button>
            </section>

            <section className="bg-white dark:bg-gray-900 rounded-2xl shadow p-6 flex flex-col">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-lg font-semibold">Resultado da Avaliação</h2>
                <div className="flex gap-2">
                  <button
                    onClick={baixarPDF}
                    disabled={!resultado}
                    className="text-sm text-blue-600 dark:text-blue-400 flex items-center gap-2 disabled:opacity-50"
                  >
                    <Download className="w-4 h-4" /> PDF
                  </button>
                  <button
                    onClick={baixarDOCX}
                    disabled={!resultado}
                    className="text-sm text-blue-600 dark:text-blue-400 flex items-center gap-2 disabled:opacity-50"
                  >
                    <Download className="w-4 h-4" /> DOCX
                  </button>
                </div>
              </div>
              
              {usandoBackup && (
                <div className="mb-2 p-2 text-sm bg-yellow-100 text-yellow-800 rounded">
                  ⚠️ Resultado gerado com fontes alternativas (backup).
                </div>
              )}
              {fontesFalharam.length > 0 && (
                <div className="mb-2 p-2 text-sm bg-red-100 text-red-800 rounded">
                  ❌ Algumas fontes falharam: {fontesFalharam.join(", ")}
                </div>
              )}
              
              <div className="flex-1 prose dark:prose-invert max-w-none p-4 bg-gray-50 dark:bg-gray-800 rounded-lg overflow-y-auto">
                {resultado ? (
                  <ReactMarkdown remarkPlugins={[remarkGfm as any]}>
                    {resultado}
                  </ReactMarkdown>
                ) : (
                  <div className="text-sm text-gray-500 dark:text-gray-400">
                    Resultado aparecerá aqui...
                  </div>
                )}
              </div>
            </section>

            <section className="bg-white dark:bg-gray-900 rounded-2xl shadow p-6 flex flex-col space-y-4 lg:col-span-2">
              <h2 className="text-lg font-semibold flex items-center gap-2">
                <MessageSquare className="w-5 h-5" /> Chat sobre a Avaliação
              </h2>
              <div className="flex-1 min-h-[300px] p-4 bg-gray-50 dark:bg-gray-800 rounded-lg overflow-y-auto space-y-3">
                {chatMessages.length === 0 && (
                  <div className="text-sm text-gray-500 text-center py-8">
                    Faça perguntas sobre a avaliação realizada
                  </div>
                )}
                {chatMessages.map((m, idx) => (
                  <div
                    key={idx}
                    className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
                  >
                    <div
                      className={`p-3 rounded-lg max-w-[80%] ${
                        m.role === "user"
                          ? "bg-blue-600 text-white"
                          : "bg-gray-200 dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                      }`}
                    >
                      <ReactMarkdown remarkPlugins={[remarkGfm as any]}>
                        {m.content}
                      </ReactMarkdown>
                    </div>
                  </div>
                ))}
                {chatLoading && (
                  <div className="flex justify-start">
                    <div className="p-3 rounded-lg bg-gray-200 dark:bg-gray-700">
                      <div className="flex gap-1">
                        <div className="w-2 h-2 bg-gray-500 rounded-full animate-bounce" />
                        <div className="w-2 h-2 bg-gray-500 rounded-full animate-bounce delay-100" />
                        <div className="w-2 h-2 bg-gray-500 rounded-full animate-bounce delay-200" />
                      </div>
                    </div>
                  </div>
                )}
              </div>
              <div className="flex gap-2">
                <input
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && !chatLoading && handleSendChat()}
                  disabled={chatLoading || !resultado}
                  className="flex-1 rounded-lg px-3 py-2 border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 disabled:opacity-50"
                  placeholder={resultado ? "Digite sua pergunta..." : "Realize uma avaliação primeiro"}
                />
                <button
                  onClick={handleSendChat}
                  disabled={chatLoading || !resultado || !chatInput.trim()}
                  className="bg-blue-600 text-white px-4 py-2 rounded-lg flex items-center gap-2 disabled:opacity-50"
                >
                  <Send className="w-4 h-4" />
                </button>
              </div>
            </section>
          </main>
        </div>
      </div>
    </ThemeProvider>
  );
}