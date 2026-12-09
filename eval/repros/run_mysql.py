import pymysql,sys,re
sql=re.sub(r"--[^\n]*","",open(sys.argv[1]).read())
c=pymysql.connect(host='127.0.0.1',port=3307,user="fuzz",password="fuzz",autocommit=True); k=c.cursor()
k.execute("DROP DATABASE IF EXISTS repro"); k.execute("CREATE DATABASE repro"); k.execute("USE repro")
for s in [x.strip() for x in re.split(r";", sql) if x.strip() and not x.strip().startswith('--')]:
    s=s.rstrip(';')
    try:
        k.execute(s)
        if k.description: print('>',s[:90].replace('\n',' '),'\n ',k.fetchall()[:6])
    except Exception as e: print('ERR',s[:60],e)
k.execute("DROP DATABASE repro")
