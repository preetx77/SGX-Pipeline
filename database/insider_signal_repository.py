from database.database import DatabaseManager


class InsiderSignalRepository:

    def __init__(self):
        self.db = DatabaseManager()

    def insert(self, signal):

        query = """
        INSERT INTO insider_signals (

            announcement_id,
            company_name,
            stock_code,
            director_name,
            signal,
            signal_type,
            direction,
            decision,
            confidence,
            shares,
            price,
            value,
            direct_interest_before,
            direct_interest_after,
            trans_seq,
            created_at

        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """

        self.db.execute(
            query,
            (
                signal.announcement_id,
                signal.company_name,
                signal.stock_code,
                signal.director_name,
                int(signal.signal),
                signal.signal_type,
                signal.direction,
                signal.decision,
                signal.confidence,
                signal.shares,
                signal.price,
                signal.value,
                signal.direct_interest_before,
                signal.direct_interest_after,
                signal.trans_seq,
                signal.created_at
            )
        )

    def exists(self, announcement_id):

        query = """
        SELECT 1
        FROM insider_signals
        WHERE announcement_id = ?
        LIMIT 1
        """

        return self.db.fetchone(
            query,
            (announcement_id,)
        ) is not None
    
    def exists_by_key(self, announcement_id, trans_seq=None):
        """
        Check if signal already exists using (announcement_id, trans_seq) key.
        If trans_seq is None, falls back to announcement_id only (backward compatible).
        """
        
        if trans_seq is None:
            # Backward compatible: check by announcement_id only
            return self.exists(announcement_id)
        
        query = """
        SELECT 1
        FROM insider_signals
        WHERE announcement_id = ? AND trans_seq = ?
        LIMIT 1
        """
        
        return self.db.fetchone(
            query,
            (announcement_id, trans_seq)
        ) is not None

    def latest(self, stock_code):

        query = """
        SELECT *
        FROM insider_signals
        WHERE stock_code = ?
        ORDER BY created_at DESC
        LIMIT 1
        """

        return self.db.fetchone(query, (stock_code,))

    def get_all(self):

        query = """
        SELECT *
        FROM insider_signals
        ORDER BY created_at DESC
        """

        return self.db.fetchall(query)

    def close(self):
        """Close database connection"""
        self.db.close()
