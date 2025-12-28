# cleanup_other_envelopes_sql.py
from sqlalchemy import text
from app.db.session import engine


def main():
    print("🚀 Démarrage du nettoyage des enveloppes 'other_unknown'...")

    with engine.begin() as conn:
        # 1) On cherche les groupes avec doublons.
        #    🔹 GROUP_CONCAT est dispo sur SQLite.
        rows = conn.execute(
            text(
                """
                SELECT
                    user_id,
                    budget_id,
                    category_key,
                    GROUP_CONCAT(id) AS ids_csv,
                    COUNT(*)          AS cnt,
                    SUM(planned_amount) AS total_planned,
                    SUM(spent_amount)   AS total_spent
                FROM envelopes
                WHERE category_key = 'other_unknown'
                GROUP BY user_id, budget_id, category_key
                HAVING COUNT(*) > 1
                """
            )
        ).mappings().all()

        if not rows:
            print("✅ Aucun doublon 'other_unknown' trouvé, rien à faire.")
            return

        for row in rows:
            user_id = row["user_id"]
            budget_id = row["budget_id"]
            ids_csv = row["ids_csv"] or ""
            cnt = row["cnt"]
            total_planned = float(row["total_planned"] or 0.0)
            total_spent = float(row["total_spent"] or 0.0)

            # On récupère la liste des ids et on les trie
            ids = sorted(int(x) for x in ids_csv.split(",") if x.strip())
            if len(ids) < 2:
                continue

            keep_id = ids[0]
            other_ids = ids[1:]

            print(
                f"➡️ user_id={user_id}, budget_id={budget_id} : "
                f"{cnt} enveloppes 'other_unknown' (on garde id={keep_id}, on supprime {other_ids})"
            )

            # 2) On met à jour l'enveloppe à garder avec les sommes globales
            conn.execute(
                text(
                    """
                    UPDATE envelopes
                    SET planned_amount = :planned,
                        spent_amount   = :spent
                    WHERE id = :keep_id
                    """
                ),
                {
                    "planned": total_planned,
                    "spent": total_spent,
                    "keep_id": keep_id,
                },
            )

            # 3) On supprime les doublons
            for oid in other_ids:
                conn.execute(
                    text("DELETE FROM envelopes WHERE id = :id"),
                    {"id": oid},
                )

        print("✅ Nettoyage terminé.")


if __name__ == "__main__":
    main()