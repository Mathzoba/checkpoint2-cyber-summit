import oracledb
from flask import Flask, request, jsonify, render_template
from datetime import datetime

app = Flask(__name__)

DB_CONFIG = {
    "user":     "rm556649",          
    "password": "280306",         
    "dsn":      "oracle.fiap.com.br:1521/orcl"
}


def get_connection():
    """Retorna uma conexão com o banco Oracle."""
    return oracledb.connect(**DB_CONFIG)



@app.route("/")
def index():
    return render_template("index.html")



@app.route("/varredura", methods=["POST"])
def varredura_anti_bot():
    """
    Executa bloco PL/SQL com cursor explícito para:
      1. Varrer inscrições PENDING do evento informado.
      2. Detectar e-mails suspeitos (domínios descartáveis ou malformados).
      3. Cancelar a inscrição do bot.
      4. Reduzir TRUST_SCORE em 15 pontos.
      5. Registrar em LOG_AUDITORIA.
    """
    data = request.get_json()
    evento_id = data.get("evento_id")

    if not evento_id:
        return jsonify({"erro": "ID do evento é obrigatório."}), 400

    try:
        evento_id = int(evento_id)
    except ValueError:
        return jsonify({"erro": "ID do evento deve ser um número inteiro."}), 400

    # ── Bloco PL/SQL com CURSOR EXPLÍCITO ─────────────────────────────────────
    plsql_block = """
DECLARE
    -- ─── Cursor Explícito: busca todas as inscrições PENDING do evento ───────
    CURSOR c_inscricoes IS
        SELECT
            i.id          AS inscricao_id,
            i.usuario_id,
            u.email,
            u.trust_score
        FROM   inscricoes i
        JOIN   usuarios   u ON u.id = i.usuario_id
        WHERE  i.status      = 'PENDING'
          AND  i.evento_id   = :p_evento_id
        FOR UPDATE OF i.status, u.trust_score;   -- bloqueia linhas para update

    -- ─── Variáveis de trabalho ───────────────────────────────────────────────
    v_registro      c_inscricoes%ROWTYPE;
    v_eh_bot        BOOLEAN  := FALSE;
    v_motivo        VARCHAR2(200);
    v_total_bots    NUMBER   := 0;
    v_total_scan    NUMBER   := 0;

    -- ─── Função interna: verifica se o e-mail é suspeito ─────────────────────
    FUNCTION email_suspeito(p_email IN VARCHAR2) RETURN BOOLEAN IS
        v_dominio  VARCHAR2(100);
        v_partes   NUMBER;
    BEGIN
        -- 1. Verificação de formato básico: deve conter exatamente um '@'
        v_partes := REGEXP_COUNT(p_email, '@');
        IF v_partes <> 1 THEN
            RETURN TRUE;
        END IF;

        -- 2. Extrai o domínio (parte após o '@')
        v_dominio := LOWER(SUBSTR(p_email, INSTR(p_email, '@') + 1));

        -- 3. O domínio deve ter pelo menos um ponto
        IF INSTR(v_dominio, '.') = 0 THEN
            RETURN TRUE;
        END IF;

        -- 4. Lista de domínios descartáveis/temporários conhecidos
        IF v_dominio IN (
            'fake.com', 'temp-mail.com', 'tempmail.com', 'mailinator.com',
            'guerrillamail.com', 'throwam.com', 'yopmail.com', 'trashmail.com',
            'sharklasers.com', 'dispostable.com', 'maildrop.cc', 'tempr.email',
            'fakeinbox.com', 'spam4.me', 'getairmail.com', 'filzmail.com',
            '10minutemail.com', 'temp-mail.org', 'discard.email', 'bots.com'
        ) THEN
            RETURN TRUE;
        END IF;

        -- 5. Padrão suspeito: domínio com apenas números ou com "bot" / "fake" / "spam"
        IF REGEXP_LIKE(v_dominio, '^[0-9]+\..+$') THEN
            RETURN TRUE;
        END IF;
        IF REGEXP_LIKE(v_dominio, '(bot|fake|spam|temp|trash|junk)') THEN
            RETURN TRUE;
        END IF;

        RETURN FALSE;
    END email_suspeito;

BEGIN
    -- ─── Abre o cursor e itera sobre cada inscrição ──────────────────────────
    FOR v_registro IN c_inscricoes LOOP
        v_total_scan := v_total_scan + 1;
        v_eh_bot     := FALSE;
        v_motivo     := NULL;

        -- ── Avalia se o e-mail é suspeito ────────────────────────────────────
        IF email_suspeito(v_registro.email) THEN
            v_eh_bot := TRUE;
            v_motivo := 'E-mail suspeito ou dominio descartavel: ' || v_registro.email;
        END IF;

        -- ── Se detectado como bot: cancela + penaliza + loga ─────────────────
        IF v_eh_bot THEN
            v_total_bots := v_total_bots + 1;

            -- Cancela a inscrição
            UPDATE inscricoes
               SET status = 'CANCELLED'
             WHERE id = v_registro.inscricao_id;

            -- Reduz TRUST_SCORE em 15 pontos (mínimo 0)
            UPDATE usuarios
               SET trust_score = GREATEST(trust_score - 15, 0)
             WHERE id = v_registro.usuario_id;

            -- Registra em LOG_AUDITORIA
            INSERT INTO log_auditoria (inscricao_id, motivo, data)
            VALUES (
                v_registro.inscricao_id,
                v_motivo,
                SYSDATE
            );
        END IF;
    END LOOP;

    -- ── Persistência: confirma todas as alterações ────────────────────────────
    COMMIT;

    -- ── Retorna resultados via bind variables de saída ────────────────────────
    :p_total_scan := v_total_scan;
    :p_total_bots := v_total_bots;

EXCEPTION
    WHEN OTHERS THEN
        -- Rollback em caso de qualquer erro inesperado
        ROLLBACK;
        :p_total_scan := -1;
        :p_total_bots := -1;
        RAISE;
END;
"""

    conn = None
    try:
        conn = get_connection()
        cur  = conn.cursor()

        # Bind variables de saída
        p_total_scan = cur.var(int)
        p_total_bots = cur.var(int)

        cur.execute(
            plsql_block,
            p_evento_id=evento_id,
            p_total_scan=p_total_scan,
            p_total_bots=p_total_bots,
        )

        total_scan = p_total_scan.getvalue()
        total_bots = p_total_bots.getvalue()

        return jsonify({
            "sucesso":     True,
            "evento_id":   evento_id,
            "total_scan":  total_scan,
            "total_bots":  total_bots,
            "mensagem":    f"Varredura concluída. {total_bots} bot(s) neutralizado(s) de {total_scan} inscrição(ões) analisada(s).",
            "timestamp":   datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
        })

    except oracledb.DatabaseError as e:
        error, = e.args
        # Rollback garantido pela cláusula EXCEPTION do bloco PL/SQL, mas segurança extra:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        return jsonify({
            "sucesso": False,
            "erro":    f"Erro Oracle {error.code}: {error.message.strip()}",
        }), 500

    except Exception as e:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        return jsonify({"sucesso": False, "erro": str(e)}), 500

    finally:
        if conn:
            conn.close()


# ─── Rota de Histórico de Logs ─────────────────────────────────────────────────
@app.route("/logs/<int:evento_id>", methods=["GET"])
def buscar_logs(evento_id):
    """Retorna os últimos registros de auditoria para o evento informado."""
    sql = """
        SELECT
            la.id,
            la.inscricao_id,
            u.email,
            u.trust_score,
            la.motivo,
            TO_CHAR(la.data, 'DD/MM/YYYY HH24:MI:SS') AS data_log
        FROM   log_auditoria la
        JOIN   inscricoes     i  ON i.id  = la.inscricao_id
        JOIN   usuarios       u  ON u.id  = i.usuario_id
        WHERE  i.evento_id = :p_evento_id
        ORDER  BY la.data DESC
        FETCH FIRST 50 ROWS ONLY
    """
    conn = None
    try:
        conn = get_connection()
        cur  = conn.cursor()
        cur.execute(sql, p_evento_id=evento_id)

        cols = [d[0].lower() for d in cur.description]
        rows = [dict(zip(cols, row)) for row in cur.fetchall()]

        return jsonify({"sucesso": True, "logs": rows})

    except oracledb.DatabaseError as e:
        error, = e.args
        return jsonify({"sucesso": False, "erro": f"Erro Oracle {error.code}: {error.message.strip()}"}), 500
    finally:
        if conn:
            conn.close()


if __name__ == "__main__":
    app.run(debug=True, port=5000)
