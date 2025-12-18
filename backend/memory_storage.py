from typing import Dict, List, Any
from datetime import datetime, timedelta
from config import logger

# Armazenamento de dados
historico_conversas: Dict[str, List[Dict[str, str]]] = {}
sessions_data: Dict[str, Dict] = {}

# NOVO: Armazenamento dos Agentes RAG (Chains do LangChain)
rag_chains: Dict[str, Any] = {} 

def save_session_data(session_id: str, data: Dict):
    sessions_data[session_id] = {
        **sessions_data.get(session_id, {}), 
        **data, 
        "last_updated": datetime.now()
    }

def validate_session(session_id: str) -> bool:
    return session_id in historico_conversas

def cleanup_old_sessions():
    cutoff_time = datetime.now() - timedelta(hours=24)
    sessions_to_remove = []
    
    for session_id, data in list(sessions_data.items()):
        if data.get("last_updated", datetime.now()) < cutoff_time:
            sessions_to_remove.append(session_id)
    
    for session_id in sessions_to_remove:
        historico_conversas.pop(session_id, None)
        sessions_data.pop(session_id, None)
        rag_chains.pop(session_id, None) # Limpa a chain também
        logger.info(f"Sessão {session_id} removida por inatividade")