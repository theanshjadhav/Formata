import hashlib
import os
import time
import uuid
from pathlib import Path

from sqlalchemy import JSON, Column, Float, Integer, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Session


class Base(DeclarativeBase):
    pass


class Record(Base):
    """Versioned workflow records. Files are private and addressed by dataset prefix."""

    __tablename__ = "workflow_records"
    id = Column(String, primary_key=True)
    dataset = Column(String, index=True, nullable=False)
    owner = Column(String, index=True, nullable=False)
    kind = Column(String, nullable=False)
    revision = Column(Integer, nullable=False, default=1)
    data = Column(JSON, nullable=False)
    created = Column(Float, default=time.time)
    __mapper_args__ = {"version_id_col": revision}


db = create_engine(
    os.getenv("DATABASE_URL", "sqlite:///formata.db"), pool_pre_ping=True
)
bucket = os.getenv("S3_BUCKET")
root = Path(os.getenv("FORMATA_STORAGE", "storage/workspace"))


def uid():
    return uuid.uuid4().hex


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def client():
    import boto3

    return boto3.client("s3", endpoint_url=os.getenv("S3_ENDPOINT"))


def put(dataset, content):
    key = dataset + "/" + uid()
    if bucket:
        client().put_object(Bucket=bucket, Key=key, Body=content)
    else:
        path = root / key
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(content)
    return key


def read(key):
    if bucket:
        return client().get_object(Bucket=bucket, Key=key)["Body"].read()
    return (root / key).read_bytes()


def purge(dataset):
    if bucket:
        s3 = client()
        for page in s3.get_paginator("list_objects_v2").paginate(
            Bucket=bucket, Prefix=dataset + "/"
        ):
            for obj in page.get("Contents", []):
                s3.delete_object(Bucket=bucket, Key=obj["Key"])
    else:
        for path in (root / dataset).glob("*"):
            path.unlink(missing_ok=True)


def record(session, kind, dataset, owner, data, key=None):
    obj = Record(id=key or uid(), kind=kind, dataset=dataset, owner=owner, data=data)
    session.add(obj)
    return obj


def expire():
    with Session(db) as session:
        old = (
            session.query(Record)
            .filter(Record.kind == "dataset", Record.created < time.time() - 86400)
            .all()
        )
        for item in old:
            purge(item.id)
            session.query(Record).filter_by(dataset=item.id).delete(
                synchronize_session=False
            )
        session.commit()
