"""Local settings, consistent database backups and GitHub release notifications."""
import json
import re
import shutil
import sqlite3
import ssl
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request,urlopen

REPOSITORY='miachen0908-afk/huazhu-teacher-workbench'
VERSION='1.2.8'
LOCK=threading.RLock()


def defaults():
 return {'auto_check':True,'auto_backup':False,'backup_directory':str(Path.home()/'Documents/归档助手备份'),'last_backup':None,'release':None,'last_check':0,'check_error':''}


def read(ws):
 try:data=json.loads((ws.directory/'应用设置.json').read_text())
 except (OSError,ValueError):data={}
 return {**defaults(),**data}


def write(ws,data):
 from .material_documents import atomic_write
 atomic_write(ws.directory/'应用设置.json',json.dumps(data,ensure_ascii=False,indent=2).encode())


def info(ws):
 with LOCK:
  data=read(ws)
 return {**data,'version':VERSION,'repository':REPOSITORY,'data_directory':str(ws.directory),
         'archive_directory':str(ws.current_archive_location()),'release_page':f'https://github.com/{REPOSITORY}/releases',
         'backup_scope':'数据库及运行数据内的文件；外部归档目录和视频原件需另外备份。'}


def save(ws,data):
 with LOCK:
  old=read(ws)
  for key in ('auto_check','auto_backup'):
   if type(data.get(key)) is not bool:raise ValueError('请选择更新及备份方式。')
   old[key]=data[key]
  write(ws,old)
 return info(ws)


def version(value):
 match=re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)',value or '')
 return tuple(map(int,match.groups())) if match else None


def fetch_release():
 url=f'https://api.github.com/repos/{REPOSITORY}/releases/latest'
 request=Request(url,headers={'Accept':'application/vnd.github+json','User-Agent':'HuazhuArchiveAssistant/'+VERSION})
 try:
  with urlopen(request,timeout=12) as response:return json.load(response)
 except URLError as error:
  if not isinstance(error.reason,ssl.SSLCertVerificationError):raise
  # Python on macOS can lack trusted certificates even when the OS has them.
  curl='/usr/bin/curl' if sys.platform=='darwin' else shutil.which('curl.exe' if sys.platform=='win32' else 'curl')
  if not curl:raise
  try:
   result=subprocess.run([curl,'--fail','--silent','--show-error','--max-time','12',
                          '--header','Accept: application/vnd.github+json',
                          '--user-agent','HuazhuArchiveAssistant/'+VERSION,url],
                         capture_output=True,check=True,timeout=15)
   return json.loads(result.stdout)
  except (OSError,subprocess.SubprocessError,ValueError):
   raise error


def check(ws,force=False):
 with LOCK:
  data=read(ws)
  if not force and (not data['auto_check'] or time.time()-data['last_check']<21600):return info(ws)
  try:
   release=fetch_release()
   tag=release.get('tag_name','');url=release.get('html_url','')
   if not version(tag) or release.get('draft') or release.get('prerelease') or not url.startswith(f'https://github.com/{REPOSITORY}/releases/tag/'):
    raise ValueError('发布版本信息无效，请到 GitHub 核对。')
   data.update(release={'version':tag,'notes':str(release.get('body') or '')[:12000],'url':url,'newer':version(tag)>version(VERSION)},check_error='')
  except HTTPError as error:
   data['check_error']='尚未发布正式 Release。上传代码本身不会触发版本通知。' if error.code==404 else '暂时无法检查更新，请稍后重试。'
  except URLError as error:
   data['check_error']=('更新检查失败：HTTPS 证书验证失败。请通过发布页查看新版。'
                        if isinstance(error.reason,ssl.SSLCertVerificationError) else '暂时无法检查更新，请确认能够连接 GitHub。')
  except (OSError,ValueError,TypeError):data['check_error']='暂时无法检查更新，请确认能够连接 GitHub。'
  data['last_check']=time.time();write(ws,data)
  return info(ws)


def backup(ws):
 from . import material_documents
 with LOCK,material_documents.LOCK:
  settings=read(ws);root=Path(settings['backup_directory']).expanduser().resolve()
  if root.is_relative_to(ws.directory):raise ValueError('备份目录必须位于运行数据目录之外。')
  root.mkdir(parents=True,exist_ok=True)
  destination=root/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
  stage=root/('.'+destination.name);stage.mkdir()
  try:
   for child in ws.directory.iterdir():
    if child.name in ('archive.sqlite3','archive.sqlite3-wal','archive.sqlite3-shm','预览缓存','浏览器会话'):continue
    if child.is_symlink():continue
    if child.is_dir():shutil.copytree(child,stage/child.name,symlinks=True)
    elif child.is_file():shutil.copy2(child,stage/child.name)
   with ws.connect() as source:
    target=sqlite3.connect(stage/'archive.sqlite3')
    try:
     source.backup(target)
     if target.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('备份校验失败。')
    finally:target.close()
   (stage/'备份说明.txt').write_text('数据库及运行数据内文件。外部归档目录及视频原件不包含在此备份。恢复前请关闭程序，并保留原数据。',encoding='utf-8')
   stage.rename(destination)
  except BaseException:
   shutil.rmtree(stage,ignore_errors=True);raise
  settings.pop('backup_error',None)
  settings['last_backup']={'time':datetime.now().isoformat(timespec='seconds'),'path':str(destination)};write(ws,settings)
  return info(ws)


def startup(ws):
 data=read(ws)
 if data['auto_backup'] and (not data['last_backup'] or not data['last_backup']['time'].startswith(datetime.now().strftime('%Y-%m-%d'))):
  try:backup(ws)
  except (OSError,ValueError) as error:
   with LOCK:
    data=read(ws);data['backup_error']='自动备份未成功：'+str(error);write(ws,data)
