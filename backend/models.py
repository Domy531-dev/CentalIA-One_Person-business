from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime,timezone

db=SQLAlchemy()
class Owner(UserMixin,db.Model):
    id=db.Column(db.Integer,primary_key=True)
    name=db.Column(db.String(120),nullable=False)
    email=db.Column(db.String(254),nullable=False,unique=True)
    password=db.Column(db.String(256),nullable=False)
    face_template=db.Column(db.Text)
class Record(db.Model):
    id=db.Column(db.Integer,primary_key=True)
    kind=db.Column(db.String(40),index=True,nullable=False)
    data=db.Column(db.JSON,nullable=False)
    created=db.Column(db.String(40),nullable=False,default=lambda:datetime.now(timezone.utc).isoformat())
class Audit(db.Model):
    id=db.Column(db.Integer,primary_key=True)
    action=db.Column(db.String(100),nullable=False)
    resource=db.Column(db.String(100),nullable=False)
    details=db.Column(db.JSON,nullable=False,default=dict)
    created=db.Column(db.String(40),nullable=False,default=lambda:datetime.now(timezone.utc).isoformat())
