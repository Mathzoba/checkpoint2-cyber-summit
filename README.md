# Global Cyber Summit — Anti-Bot Scanner
**FIAP · Checkpoint 2 · Mastering Relational and Non Relational Databases 2026**

---

## Estrutura do Projeto

```
cyber_summit/
├── app.py                  ← Backend Flask + PL/SQL
├── requirements.txt
├── templates/
│   └── index.html          ← Interface web
└── README.md
```

---

## Como Executar

### 1. Instalar dependências
```bash
pip install -r requirements.txt
```

### 2. Configurar credenciais Oracle
Edite `app.py` e altere:
```python
DB_CONFIG = {
    "user":     "rmXXXXX",      # Seu RM
    "password": "DDMMAAAA",     # Sua data de nascimento
    "dsn":      "oracle.fiap.com.br:1521/orcl"
}
```

### 3. Rodar a aplicação
```bash
python app.py
```
Acesse: http://localhost:5000

---

## Critérios de Avaliação Atendidos

| Critério | Peso | Como foi implementado |
|---|---|---|
| Originalidade da Interface | 20% | Interface cyberpunk com terminal animado, fonte Share Tech Mono, efeitos de scanline e grid neon |
| Cursor Explícito correto | 40% | `CURSOR c_inscricoes IS SELECT … FOR UPDATE` com `FOR v_registro IN c_inscricoes LOOP` |
| Tratamento de Exceções + Commit/Rollback | 20% | `COMMIT` explícito no bloco, `EXCEPTION WHEN OTHERS THEN ROLLBACK; RAISE` + try/except Python com `conn.rollback()` |
| Complexidade da Lógica de Negócio | 20% | Função interna `email_suspeito`, checagem de formato, lista de 20 domínios descartáveis, padrões REGEXP |

---

## Lógica PL/SQL — Resumo

```sql
DECLARE
    CURSOR c_inscricoes IS
        SELECT i.id, i.usuario_id, u.email, u.trust_score
        FROM   inscricoes i JOIN usuarios u ON u.id = i.usuario_id
        WHERE  i.status = 'PENDING' AND i.evento_id = :p_evento_id
        FOR UPDATE OF i.status, u.trust_score;

    FUNCTION email_suspeito(p_email VARCHAR2) RETURN BOOLEAN IS …

BEGIN
    FOR v_registro IN c_inscricoes LOOP
        IF email_suspeito(v_registro.email) THEN
            UPDATE inscricoes  SET status      = 'CANCELLED'          WHERE id = v_registro.inscricao_id;
            UPDATE usuarios    SET trust_score = GREATEST(trust_score - 15, 0) WHERE id = v_registro.usuario_id;
            INSERT INTO log_auditoria (inscricao_id, motivo, data) VALUES (…);
        END IF;
    END LOOP;
    COMMIT;
EXCEPTION
    WHEN OTHERS THEN ROLLBACK; RAISE;
END;
```

---

## Tabelas Utilizadas

| Tabela | Operação |
|---|---|
| `INSCRICOES` | SELECT (cursor) + UPDATE status → CANCELLED |
| `USUARIOS` | UPDATE trust_score − 15 |
| `LOG_AUDITORIA` | INSERT com motivo e timestamp |
