from app import db


class GameState(db.Model):
    id = db.Column(db.String(64), primary_key=True)
    data = db.Column(db.Text, nullable=False)