# 📋 Explicação do Erro: ModuleNotFoundError: No module named 'langchain.chains'

## 🔴 Erro Encontrado

```
File "/home/pmachado.joao@sp01.local/Documentos/agente_pbd/backend/rag_chatbot.py", line 8, in <module>
    from langchain.chains import RetrievalQA
ModuleNotFoundError: No module named 'langchain.chains'
```

## 🔍 Causa do Problema

O código está tentando importar `RetrievalQA` usando o caminho antigo:
```python
from langchain.chains import RetrievalQA  # ❌ Caminho antigo
```

Nas versões modernas do LangChain (0.1.0+), a estrutura de módulos foi reorganizada:

1. **LangChain foi dividido em múltiplos pacotes:**
   - `langchain-core` - Funcionalidades core
   - `langchain-community` - Integrações com ferramentas externas
   - `langchain-openai` - Integração com OpenAI
   - `langchain` - Pacote principal (agora mais leve)

2. **Muitos imports mudaram de caminho:**
   - `langchain.schema.Document` → `langchain_core.documents.Document`
   - `langchain.prompts.PromptTemplate` → `langchain_core.prompts.PromptTemplate`
   - `langchain.chains.RetrievalQA` → `langchain.chains.retrieval_qa.base.RetrievalQA`

## ✅ Solução Aplicada

Corrigi os imports no arquivo `rag_chatbot.py`:

```python
# ANTES (❌)
from langchain.chains import RetrievalQA
from langchain.schema import Document
from langchain.prompts import PromptTemplate

# DEPOIS (✅)
from langchain.chains.retrieval_qa.base import RetrievalQA
from langchain_core.documents import Document
from langchain_core.prompts import PromptTemplate
```

## 📦 Dependências Necessárias

Certifique-se de que estas bibliotecas estão instaladas:

```bash
pip install langchain
pip install langchain-core
pip install langchain-community
pip install langchain-openai
pip install langchain-text-splitters
```

Ou instale tudo de uma vez:
```bash
pip install langchain langchain-core langchain-community langchain-openai langchain-text-splitters
```

## 🎯 Verificação

Para verificar se está tudo instalado corretamente:
```bash
python3 -c "from langchain.chains.retrieval_qa.base import RetrievalQA; print('✅ OK')"
```

## 📚 Referências

- [LangChain Migration Guide](https://python.langchain.com/docs/get_started/introduction)
- [LangChain Chains Documentation](https://python.langchain.com/docs/modules/chains/)


