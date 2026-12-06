"""Join existing repositories into a single atomic unit of work."""


class JoinedConnection:
    def __init__(self, connection):
        self.connection = connection

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, parameters=()):
        if sql.strip().upper().startswith("BEGIN") and self.connection.in_transaction:
            return self.connection.execute("SELECT 1")
        return self.connection.execute(sql, parameters)

    def __getattr__(self, name):
        return getattr(self.connection, name)


class JoinedDatabase:
    def __init__(self, database):
        self.database = database
        self.connection = JoinedConnection(database.connection)
        self.directory = database.directory

    @property
    def actor(self):
        return self.database.actor
