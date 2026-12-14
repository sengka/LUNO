"""Yalnız yeni ve izole qa-s9-344361 SQLite dosyasında kullanılan test verisi."""
import os
from pathlib import Path
from datetime import date, datetime, timezone
from app.database import Base, engine, SessionLocal
from app.models import User, Project, ProjectMember, Task, Sprint, Label
from app.models.enums import Priority, TaskStatus
from app.core.security import get_password_hash
url = os.environ.get('DATABASE_URL', '')
assert url.startswith('sqlite:///') and 'qa-s9-344361' in url
assert not Path(url.removeprefix('sqlite:///')).exists(), 'Mevcut veri değiştirilmez; yeni test dosyası seçin.'
Base.metadata.create_all(engine)
s = SessionLocal()
for i, (name, role) in enumerate([('Test Yönetici', 'YONETICI'), ('Ayşe Test', 'EKIP_UYESI'), ('Can Test', 'EKIP_UYESI'), ('Dış Yönetici', 'YONETICI')], 1):
    s.add(User(id=i, full_name=name, email=f's9qa{i}@ornek.com', hashed_password=get_password_hash('Luno1234'), role=role))
s.flush()
s.add(Project(id=1, name='Arama ve Rapor QA', start_date=date(2026,12,1), end_date=date(2026,12,31), created_by_id=1)); s.flush()
for i in [1,2,3]: s.add(ProjectMember(project_id=1, user_id=i))
s.add_all([Sprint(id=1, project_id=1, name='Sprint 9', start_date=date(2026,12,8), end_date=date(2026,12,14)), Sprint(id=2, project_id=1, name='Diğer sprint', start_date=date(2026,12,15), end_date=date(2026,12,21))])
label = Label(id=1, project_id=1, name='Arayüz', color='#3A4CA0'); s.add(label); s.flush()
now = datetime(2026,12,13,10,tzinfo=timezone.utc)
for i in range(1,16):
    task=Task(id=i, project_id=1, title=f'Arama görevi {i:02}', status=TaskStatus.TODO, priority=Priority.YUKSEK, assignee_id=2, created_by_id=1, sprint_id=1, story_points=1, position=i-1, start_date=date(2026,12,8), due_date=date(2026,12,14), created_at=now, updated_at=now)
    task.labels.append(label); s.add(task)
s.add(Task(id=16, project_id=1, title='Tamamlanan iş', status=TaskStatus.DONE, priority=Priority.DUSUK, assignee_id=2, created_by_id=1, sprint_id=1, story_points=5, completed_at=now, created_at=now, updated_at=now))
old=datetime(2026,12,1,10,tzinfo=timezone.utc)
s.add(Task(id=17, project_id=1, title='Önceki ayırıcı kayıt', status=TaskStatus.DONE, assignee_id=3, created_by_id=1, sprint_id=2, story_points=3, created_at=old, updated_at=old, completed_at=old))
s.add(Task(id=18, project_id=1, title='Başka kişinin işi', status=TaskStatus.TODO, priority=Priority.ORTA, assignee_id=3, created_by_id=1, sprint_id=2, story_points=2, created_at=now, updated_at=now))
s.commit(); s.close()
print('İzole QA: 4 kullanıcı, 1 proje, 2 sprint, 18 görev oluşturuldu.')
