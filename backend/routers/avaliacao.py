import uuid
import logging
from datetime import datetime
from fastapi import APIRouter, HTTPException, UploadFile, File, BackgroundTasks, status
from fastapi.responses import JSONResponse, FileResponse
from typing import Optional
from config import logger, TEMP_DIR, ALLOWED_EXTENSIONS, MAX_FILE_SIZE, USE_PROXY
from schemas import AvaliacaoRequest, AvaliacaoResponse, ChatRequest, ChatResponse
from memory_storage import (
    save_session_data, validate_session, historico_conversas, 
    sessions_data, cleanup_old_sessions, rag_chains
)
from ai_manager import ensure_client_or_raise, get_client, get_model
from report_generator import gerar_relatorio_pdf_formatado, gerar_relatorio_docx
from rag_chatbot import criar_chatbot, responder_qa_chain, extrair_texto_arquivo

router = APIRouter()

# ==========================================
# 📝 PROMPT COM INJEÇÃO DE ARQUIVO
# ==========================================
def gerar_prompt_avaliacao(nome_solucao: str, fontes: list, conteudo_arquivo: str = "") -> str:
    # Formata links
    fontes_txt = "\n".join([f"{i+1}. {fonte}" for i, fonte in enumerate(fontes)])
    
    # Prepara o contexto do arquivo (se houver)
    contexto_arquivo = ""
    if conteudo_arquivo:
        contexto_arquivo = f"\n\n### 📄 CONTEÚDO EXTRAÍDO DOS ARQUIVOS ANEXADOS:\n{conteudo_arquivo[:80000]} ..." # Limita tamanho para não estourar tokens se for gigante
    
    return f"""
Atue como um Especialista Sênior em Privacidade, Segurança da Informação e Compliance (DPO/CISO).
Sua missão é realizar uma auditoria profunda na solução **{nome_solucao}**.

Siga estritamente este fluxo de pensamento:
1. Analise todas as fontes fornecidas (links e conteúdo de arquivos).
2. Identifique explicitamente quais dados são coletados e para qual finalidade.
3. Avalie a solução contra os princípios da LGPD e Frameworks NIST.
4. Gere o relatório final em Markdown.

⚠️ REGRAS CRÍTICAS DE OUTPUT:
- **NÃO TRUNCAR A RESPOSTA.** Escreva o relatório completo até o fim.
- Se uma informação não constar nas fontes, escreva: "Não identificado na documentação fornecida."
- Use tabelas Markdown formatadas corretamente.
- No veredito final, seja decisivo (Aprovado/Reprovado/Ressalvas).

---
### 📋 FONTES DA AVALIAÇÃO:
{fontes_txt}

{contexto_arquivo}
---

Gere o relatório seguindo EXATAMENTE esta estrutura (não pule seções):

# RELATÓRIO DE AVALIAÇÃO DE PRIVACIDADE E IA

### 1. 📝 PERFIL DA SOLUÇÃO
#### 1.1 Identificação
- **Nome:** {nome_solucao}
- **Fornecedor:** ...
- **Categoria:** ...
- **Modelo:** ...

#### 1.2 Tratamento de Dados
- **Finalidade:** ...
- **Dados Pessoais:** ...
- **Dados Sensíveis:** ...
- **Volumetria:** ...

#### 1.3 Infraestrutura
- **Localização:** ...
- **Subprocessadores:**
  | Nome | Função | Localização |
  |------|--------|-------------|
  | ...  | ...    | ...         |

### 2. 🔒 SCORE PRIVACY BY DESIGN (LGPD)
| Princípio | Avaliação (⚫/🟡/🔴) | Análise Técnica |
|-----------|--------------------|-----------------|
| Minimização | ... | ... |
| Finalidade | ... | ... |
| Retenção | ... | ... |
| Segurança/Criptografia | ... | ... |
| Transparência | ... | ... |
| Controle do Usuário | ... | ... |

### 3. 📊 NIST PRIVACY FRAMEWORK
| Função | Status | Justificativa |
|--------|--------|---------------|
| IDENTIFY | ... | ... |
| GOVERN | ... | ... |
| CONTROL | ... | ... |
| PROTECT | ... | ... |

### 4. 🤖 NIST AI RISK MANAGEMENT (AI RMF)
- **Vieses e Fairness:** ...
- **Explicabilidade:** ...
- **Segurança Adversarial:** ...

### 5. ⚠️ MATRIZ DE RISCOS CRÍTICOS
| Risco Identificado | Nível (Alto/Médio/Baixo) | Recomendação de Mitigação |
|--------------------|--------------------------|---------------------------|
| ... | ... | ... |

### 6. ✅ CONCLUSÃO EXECUTIVA
**STATUS FINAL:** [APROVADA / APROVADA COM RESSALVAS / REPROVADA]

**Justificativa:**
[Escreva um parágrafo técnico justificando a decisão]

**Plano de Ação (Próximos Passos):**
1. ...
2. ...
"""

@router.post("/avaliar_privacidade", response_model=AvaliacaoResponse)
async def avaliar_privacidade(request: AvaliacaoRequest, background_tasks: BackgroundTasks):
    ensure_client_or_raise()
    client = get_client()
    model = get_model()
    
    background_tasks.add_task(cleanup_old_sessions)
    
    # 1. Recupera o conteúdo de PDFs já subidos
    dados_sessao = sessions_data.get(request.session_id, {})
    conteudo_contexto = dados_sessao.get("conteudo_arquivo", "")

    # 2. Extração dinâmica das URLs (Salesbud) via Playwright Async
    if request.fontes:
        logger.info(f"🌐 Extraindo conteúdo das URLs: {request.fontes}")
        try:
            from rag_chatbot import carregar_fontes_web_paginadas 
            docs_web = await carregar_fontes_web_paginadas(request.fontes)
            texto_web = "\n\n".join([d.page_content for d in docs_web])
            
            if texto_web:
                # CORREÇÃO: Usando o nome correto da variável
                conteudo_contexto += f"\n\n### 🌐 CONTEÚDO EXTRAÍDO DOS LINKS:\n{texto_web}"
            else:
                logger.error("❌ Falha: Texto extraído da URL retornou vazio.")
        except Exception as e:
            logger.error(f"Erro ao extrair links: {e}")

    # 3. Envia para o prompt (Agora com o texto da Salesbud incluso!)
    prompt = gerar_prompt_avaliacao(request.nome_solucao, request.fontes, conteudo_contexto)
    
    historico = historico_conversas.setdefault(request.session_id, [])
    if not historico:
        historico.append({"role": "system", "content": "Você é um auditor sênior de privacidade e IA. Suas respostas são completas, técnicas e extensas."})
    
    historico.append({"role": "user", "content": prompt})
    
    try:
        logger.info(f"🤖 Enviando requisição para {model}...")
        MAX_OUTPUT_TOKENS = 12000 
        
        if USE_PROXY or "gpt" in model or "gemini" in model:
            response = await client.chat.completions.create(
                model=model, 
                messages=historico, 
                max_tokens=MAX_OUTPUT_TOKENS,
                temperature=0.3
            )
            resultado = response.choices[0].message.content
        else:
            response = await client.messages.create(
                model=model, 
                max_tokens=MAX_OUTPUT_TOKENS,
                messages=historico[1:], 
                system=historico[0]['content'],
                temperature=0.3
            )
            resultado = response.content[0].text
            
    except Exception as e:
        logger.error(f"Erro IA: {e}")
        raise HTTPException(status_code=502, detail=f"Erro na geração da IA: {str(e)}")

    # Salva no histórico para o chat posterior
    historico.append({"role": "assistant", "content": resultado})
    
    save_session_data(request.session_id, {
        "resultado": resultado, 
        "nome_solucao": request.nome_solucao,
        "fontes_originais": request.fontes
    })
    
    # 4. Criação do RAG para perguntas de chat (Reforço)
    try:
        # CORREÇÃO: Usando conteudo_contexto (que unifica PDF + Web)
        textos_rag = [resultado] + request.fontes
        if conteudo_contexto:
            textos_rag.append(conteudo_contexto)
            
        chain = criar_chatbot(fontes=[], textos_arquivos=textos_rag)
        if chain:
            rag_chains[request.session_id] = chain
    except Exception as e:
        logger.warning(f"RAG falhou: {e}")

    return AvaliacaoResponse(
        resultado=resultado, 
        session_id=request.session_id, 
        timestamp=datetime.now()
    )

@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    ensure_client_or_raise()
    if not validate_session(request.session_id):
        raise HTTPException(status_code=404, detail="Sessão não encontrada")
    
    historico = historico_conversas.get(request.session_id, [])
    historico.append({"role": "user", "content": request.pergunta})
    
    resposta_final = ""
    
    if request.session_id in rag_chains:
        chain = rag_chains[request.session_id]
        resultado_rag = responder_qa_chain(chain, request.pergunta)
        resposta_final = resultado_rag["resposta"]
    else:
        client = get_client()
        model = get_model()
        try:
            msgs_recentes = historico[-6:] 
            sys_msg = "Assistente útil."
            # Lógica simplificada para chat direto
            if USE_PROXY or "gpt" in model or "gemini" in model:
                resp = await client.chat.completions.create( # <--- CORRIGIDO
                    model=model, messages=msgs_recentes, max_tokens=1000
                )
                resposta_final = resp.choices[0].message.content
            else:
                resp = await client.messages.create( # <--- CORRIGIDO
                    model=model, messages=msgs_recentes, system=sys_msg, max_tokens=1000
                )
                resposta_final = resp.content[0].text
        except Exception as e:
            logger.error(f"Erro chat: {e}")
            raise HTTPException(500, "Erro ao processar chat.")

    historico.append({"role": "assistant", "content": resposta_final})
    return ChatResponse(
        resposta=resposta_final, session_id=request.session_id, 
        timestamp=datetime.now(), historico_resumido=historico[-4:]
    )

@router.post("/upload_and_analyze/{session_id}")
async def upload_and_analyze(session_id: str, file: UploadFile = File(...)):
    if file.size > MAX_FILE_SIZE: raise HTTPException(400, "Arquivo muito grande")
    ext = file.filename.split('.')[-1].lower()
    if f".{ext}" not in ALLOWED_EXTENSIONS: raise HTTPException(400, "Extensão inválida")

    try:
        texto_extraido = extrair_texto_arquivo(file)
        
        # 🟢 SALVA O TEXTO NA SESSÃO PARA USAR DEPOIS
        dados_atuais = sessions_data.get(session_id, {})
        texto_acumulado = dados_atuais.get("conteudo_arquivo", "")
        
        # Concatena caso envie múltiplos arquivos
        novo_conteudo = texto_acumulado + "\n\n" + f"--- ARQUIVO: {file.filename} ---\n" + texto_extraido
        
        save_session_data(session_id, {
            "ultimo_arquivo": file.filename,
            "conteudo_arquivo": novo_conteudo 
        })
        
        # Cria RAG preliminar
        chain = criar_chatbot(fontes=[], textos_arquivos=[novo_conteudo])
        if chain: rag_chains[session_id] = chain
        
        return JSONResponse({"message": "OK", "filename": file.filename})
    except Exception as e:
        logger.error(f"Erro upload: {e}")
        raise HTTPException(500, f"Erro: {str(e)}")

@router.get("/download_relatorio")
async def download_relatorio(session_id: str, format: str = "pdf"):
    if not validate_session(session_id): raise HTTPException(404, "Sessão não encontrada")
    data = sessions_data.get(session_id, {})
    resultado = data.get("resultado")
    nome = data.get("nome_solucao", "Relatorio")
    if not resultado: raise HTTPException(404, "Sem resultado")
    
    if format == "pdf":
        file_bytes = gerar_relatorio_pdf_formatado(session_id, nome, resultado)
        ext, mime = "pdf", "application/pdf"
    else:
        file_bytes = gerar_relatorio_docx(session_id, nome, resultado)
        ext, mime = "docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        
    path = TEMP_DIR / f"relatorio_{session_id}.{ext}"
    with open(path, "wb") as f: f.write(file_bytes)
    return FileResponse(path, filename=f"relatorio.{ext}", media_type=mime)