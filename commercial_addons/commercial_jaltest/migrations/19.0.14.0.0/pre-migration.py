def migrate(cr, version):
    """
    Fusionne `group_commercial_user` et `group_commercial_manager` en un seul
    groupe `group_commercial_sales`.
    """
    # 1. Renommer l'ID XML de group_commercial_manager en group_commercial_sales
    # Ainsi Odoo va mettre à jour l'enregistrement au lieu de le supprimer.
    cr.execute("""
        UPDATE ir_model_data
        SET name = 'group_commercial_sales'
        WHERE module = 'commercial_jaltest' AND name = 'group_commercial_manager'
    """)

    # 2. Récupérer les ID réels des groupes
    cr.execute("""
        SELECT res_id FROM ir_model_data 
        WHERE module = 'commercial_jaltest' AND name = 'group_commercial_sales'
    """)
    res = cr.fetchone()
    sales_group_id = res[0] if res else None

    cr.execute("""
        SELECT res_id FROM ir_model_data 
        WHERE module = 'commercial_jaltest' AND name = 'group_commercial_user'
    """)
    res = cr.fetchone()
    user_group_id = res[0] if res else None

    if sales_group_id and user_group_id:
        # 3. Transférer tous les utilisateurs de l'ancien groupe 'user' vers le 'sales'
        cr.execute("""
            INSERT INTO res_groups_users_rel (gid, uid)
            SELECT %s, uid FROM res_groups_users_rel WHERE gid = %s
            ON CONFLICT DO NOTHING
        """, (sales_group_id, user_group_id))
