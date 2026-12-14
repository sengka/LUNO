"""#364 için yalnız yeni qa-364 SQLite dosyasında test verisi oluşturur."""
import os
from pathlib import Path
from datetime import date
from app.database import Base, engine, SessionLocal
from app.models import User, Project, ProjectMember, Task
from app.models.enums import TaskStatus, Priority
from app.core.security import get_password_hash
url=os.environ.get('DATABASE_URL','')
assert url.startswith('sqlite:///') and 'qa-364' in url
assert not Path(url.removeprefix('sqlite:///')).exists(), 'Mevcut dosya değiştirilmez.'
Base.metadata.create_all(engine)
s=SessionLocal()
for i,(name,role) in enumerate([('Test Yönetici','YONETICI'),('Test Üye','EKIP_UYESI'),('Dış Yönetici','YONETICI')],1):
 s.add(User(id=i,full_name=name,email=f'depqa{i}@ornek.com',role=role,hashed_password=get_password_hash('Luno1234')))
s.flush()
s.add(Project(id=1,name='Bağımlılık QA',start_date=date(2026,12,1),end_date=date(2026,12,31),created_by_id=1));s.flush()
for i in [1,2]:s.add(ProjectMember(project_id=1,user_id=i))
for i,title,start,end,parent in [(1,'Ön tasarım',14,15,None),(2,'Arayüz',16,17,None),(3,'API entegrasyonu',18,20,None),(4,'Tarihsiz öncül',None,None,None),(5,'Tasarım alt görevi',15,16,1)]:
 s.add(Task(id=i,project_id=1,title=title,status=TaskStatus.TODO,assignee_id=2,created_by_id=1,start_date=date(2026,12,start) if start else None,due_date=date(2026,12,end) if end else None,parent_id=parent,priority=Priority.ORTA))
s.flush()
for i in range(6,18):s.add(Task(id=i,project_id=1,title=f'Seçenek {i:02}',status=TaskStatus.TODO,created_by_id=1))
s.flush()
waiting=s.get(Task,2)
integration=s.get(Task,3)
waiting.depends_on_tasks.append(s.get(Task,5))
integration.depends_on_tasks.extend([waiting,s.get(Task,4)])
s.commit();s.close();print('İzole bağımlılık QA: 3 kullanıcı, 1 proje, 17 görev.')
