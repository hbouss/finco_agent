# deduplicate_other_envelopes.py
from __future__ import annotations

from sqlalchemy import text

from app.db.session import engine


def main() -> None:
    """
    Supprime les doublons d'enveloppes pour la même
    (user_id, budget_id, category_key),
    en ne gardant que l'enveloppe avec l'id le plus petit.

    On cible surtout la catégorie 'other_unknown',
    mais tu peux élargir si besoin.
    """

    with engine.begin() as conn:
        # 1) On liste les groupes en doublon
        rows = conn.execute(
            text(
                """
                SELECT
                    user_id,
                    budget_id,
                    category_key,
                    GROUP_CONCAT(id) AS ids,
                    COUNT(*) AS c
                FROM envelopes
                -- si tu veux TOUTES les catégories, enlève cette ligne WHERE
                WHERE category_key = 'other_unknown'
                GROUP BY user_id, budget_id, category_key
                HAVING COUNT(*) > 1
                """
            )
        ).mappings().all()

        total_deleted = 0

        for row in rows:
            user_id = row["user_id"]
            budget_id = row["budget_id"]
            category_key = row["category_key"]
            ids = [int(x) for x in row["ids"].split(",")]

            keep = min(ids)
            to_delete = [i for i in ids if i != keep]

            print(
                f"[user={user_id} budget={budget_id} cat={category_key}] "
                f"keep id={keep}, delete {to_delete}"
            )

            if to_delete:
                # ⚠️ script de maintenance → OK de passer par un IN direct
                id_list = ",".join(str(i) for i in to_delete)
                conn.execute(
                    text(f"DELETE FROM envelopes WHERE id IN ({id_list})")
                )
                total_deleted += len(to_delete)

        print(f"✅ Nettoyage terminé, {total_deleted} enveloppe(s) dupliquée(s) supprimée(s).")


if __name__ == "__main__":
    main()