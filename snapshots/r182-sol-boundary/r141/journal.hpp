#pragma once
#include "../r140/state.hpp"
#include <sqlite3.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <fcntl.h>
#include <unistd.h>
#include <memory>
#include <sstream>
namespace dukafix {
// Dedicated private directory, single writer process, transactionally committed SQLite journal.
// No raw admin messages, password fields, or unrestricted free text are stored.
class Journal {
    sqlite3* db=nullptr;int lease=-1;
    struct Statement {
        sqlite3_stmt* p=nullptr;
        Statement(sqlite3* d,const char* s){require(sqlite3_prepare_v2(d,s,-1,&p,nullptr)==SQLITE_OK,"prepare");}
        ~Statement(){sqlite3_finalize(p);}
        void text(int i,const std::string& v){require(sqlite3_bind_text(p,i,v.data(),int(v.size()),SQLITE_TRANSIENT)==SQLITE_OK,"bind");}
        void num(int i,int64_t v){require(sqlite3_bind_int64(p,i,v)==SQLITE_OK,"bind");}
        int step(){return sqlite3_step(p);}
        std::string col(int i){auto p1=sqlite3_column_text(p,i);return p1?reinterpret_cast<const char*>(p1):"";}
    };
    void sql(const char* s){require(sqlite3_exec(db,s,nullptr,nullptr,nullptr)==SQLITE_OK,"journal SQL");}
    static void private_file(const std::string& p,bool missing=false){
        struct stat st{};if(lstat(p.c_str(),&st)!=0){require(missing&&errno==ENOENT,"journal path");return;}
        require(S_ISREG(st.st_mode)&&st.st_uid==getuid()&&!(st.st_mode&077)&&st.st_nlink==1,"private journal file");
    }
    void close(){if(db){sqlite3_close(db);db=nullptr;}if(lease>=0){::close(lease);lease=-1;}}
    static std::string channel(Channel c){return c==Channel::Feed?"F":"T";}
    static void atom(std::ostringstream& out,const std::string& s){require(s.size()<=256,"field size");out<<s.size()<<":"<<s;}
    static void fields(std::ostringstream& out,const FIX::FieldMap& f,std::initializer_list<int> tags){
        for(int t:tags)if(has(f,t)){out<<t<<"=";atom(out,get(f,t));out<<";";}
    }
public:
    Journal(const std::string& root,const std::string& binding){
        try{
            require(!binding.empty()&&binding.size()<=256,"binding");
            struct stat st{};require(lstat(root.c_str(),&st)==0&&S_ISDIR(st.st_mode)&&st.st_uid==getuid()&&!(st.st_mode&077),"private directory");
            auto lock=root+"/writer.lock";private_file(lock,true);lease=open(lock.c_str(),O_RDWR|O_CREAT|O_NOFOLLOW|O_CLOEXEC,0600);
            require(lease>=0&&flock(lease,LOCK_EX|LOCK_NB)==0,"journal busy");
            auto file=root+"/events.sqlite";private_file(file,true);private_file(file+"-journal",true);
            int fd=open(file.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
            if(fd>=0){require(::close(fd)==0,"journal create");}
            else require(errno==EEXIST,"journal create");
            private_file(file);
            require(sqlite3_open_v2(file.c_str(),&db,SQLITE_OPEN_READWRITE|SQLITE_OPEN_CREATE|SQLITE_OPEN_FULLMUTEX,nullptr)==SQLITE_OK,"journal open");
            sql("PRAGMA journal_mode=DELETE;PRAGMA synchronous=FULL;PRAGMA foreign_keys=ON;");
            sql("CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY,v TEXT NOT NULL);"
                "CREATE TABLE IF NOT EXISTS epochs(id INTEGER PRIMARY KEY AUTOINCREMENT,channel TEXT NOT NULL);"
                "CREATE TABLE IF NOT EXISTS events(epoch INTEGER NOT NULL REFERENCES epochs(id),seq INTEGER NOT NULL,kind TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(epoch,seq));"
                "CREATE TABLE IF NOT EXISTS intents(id TEXT PRIMARY KEY,epoch INTEGER NOT NULL REFERENCES epochs(id),kind TEXT NOT NULL,payload TEXT NOT NULL);"
                "CREATE TABLE IF NOT EXISTS receipts(id TEXT PRIMARY KEY REFERENCES intents(id),evidence TEXT NOT NULL);"
                "CREATE TABLE IF NOT EXISTS executions(id TEXT PRIMARY KEY,payload TEXT NOT NULL);"
                "CREATE TABLE IF NOT EXISTS accepted_books(epoch INTEGER,seq INTEGER,PRIMARY KEY(epoch,seq),FOREIGN KEY(epoch,seq) REFERENCES events(epoch,seq));"
                "CREATE TABLE IF NOT EXISTS epoch_end(epoch INTEGER PRIMARY KEY REFERENCES epochs(id),reason TEXT NOT NULL);");
            Statement b(db,"INSERT OR IGNORE INTO meta VALUES('binding',?)");b.text(1,binding);require(b.step()==SQLITE_DONE,"binding write");
            Statement q(db,"SELECT v FROM meta WHERE k='binding'");require(q.step()==SQLITE_ROW&&q.col(0)==binding,"account binding mismatch");
            Statement integrity(db,"PRAGMA quick_check");require(integrity.step()==SQLITE_ROW&&integrity.col(0)=="ok","journal corruption");
        }catch(...){close();throw;}
    }
    ~Journal(){close();}
    Journal(const Journal&)=delete;Journal& operator=(const Journal&)=delete;
    // Calls are serialized by the owning session adapter.
    int64_t epoch(Channel c){Statement s(db,"INSERT INTO epochs(channel) VALUES(?)");s.text(1,channel(c));require(s.step()==SQLITE_DONE,"epoch");return sqlite3_last_insert_rowid(db);}
    void end_epoch(int64_t ep,const std::string& reason){
        require(ep>0&&(reason=="CONTROLLED"||reason=="TRANSPORT_LOST"||reason=="PEER_TEARDOWN"||reason=="HOLD"),"epoch end");
        Statement s(db,"INSERT INTO epoch_end VALUES(?,?)");
        s.num(1,ep);s.text(2,reason);require(s.step()==SQLITE_DONE,"epoch end write");
    }
    static std::string normalized(const FIX::Message& m){
        std::ostringstream out;auto t=type(m);
        fields(out,m.getHeader(),{35,34,52,43,122});
        if(t=="AI")fields(out,m,{55,117,537});
        else if(t=="W"){
            fields(out,m,{55,262,268});auto n=decimal(get(m,268),0);require(n>=0&&n<=10,"depth");
            for(int i=1;i<=n;++i){FIX::Group g(268,269);m.getGroup(i,g);out<<"[";fields(out,g,{269,270,271,272,273});out<<"]";}
        }else if(t=="U2")fields(out,m,{7004,15,7005,7006,7007});
        else if(t=="U3")fields(out,m,{7004,55,7008,44});
        else if(t=="8")fields(out,m,{37,17,11,41,55,54,40,39,150,38,44,14,151,6,912,12,13,544,103});
        else if(t=="U1")fields(out,m,{7004,7003}); // text omitted
        else if(t=="Y")fields(out,m,{262,281});
        else if(t=="9")fields(out,m,{37,11,41,39,102,434});
        else if(t=="j")fields(out,m,{45,372,379,380});
        else throw std::runtime_error("unqualified event");
        return out.str();
    }
    bool event(int64_t ep,const FIX::Message& m){
        auto seq=decimal(get(m.getHeader(),34),0);require(seq>0,"seq");auto payload=normalized(m);auto t=type(m);
        Statement ch(db,"SELECT channel FROM epochs WHERE id=? AND NOT EXISTS(SELECT 1 FROM epoch_end WHERE epoch=epochs.id)");ch.num(1,ep);require(ch.step()==SQLITE_ROW,"epoch missing");
        auto channel_name=ch.col(0);
        require((channel_name=="F"&&(t=="AI"||t=="W"||t=="Y"||t=="j"))||(channel_name=="T"&&(t=="U2"||t=="U3"||t=="8"||t=="U1"||t=="9"||t=="j")),"wrong channel");
        sql("BEGIN IMMEDIATE");
        try{
            Statement s(db,"INSERT OR IGNORE INTO events VALUES(?,?,?,?)");s.num(1,ep);s.num(2,seq);s.text(3,t);s.text(4,payload);require(s.step()==SQLITE_DONE,"event write");
            bool fresh=sqlite3_changes(db)==1;
            if(!fresh){
                Statement q(db,"SELECT kind,payload FROM events WHERE epoch=? AND seq=?");q.num(1,ep);q.num(2,seq);
                require(q.step()==SQLITE_ROW&&q.col(0)==t&&q.col(1)==payload,"event collision");
            }
            if(t=="8"){
                auto row=order_row(m);auto e=row.evidence;
                // Cross-generation identity index: omit session sequence/time, retain normalized order evidence.
                std::ostringstream x;fields(x,m,{37,17,11,41,55,54,40,39,150,38,44,14,151,6,912,12,13,544,103});
                Statement put(db,"INSERT OR IGNORE INTO executions VALUES(?,?)");put.text(1,e.execution);put.text(2,x.str());require(put.step()==SQLITE_DONE,"execution index");
                Statement getrow(db,"SELECT payload FROM executions WHERE id=?");getrow.text(1,e.execution);
                require(getrow.step()==SQLITE_ROW&&getrow.col(0)==x.str(),"persistent execution identity collision");
            }
            sql("COMMIT");return fresh;
        }catch(...){sqlite3_exec(db,"ROLLBACK",nullptr,nullptr,nullptr);throw;}
    }
    void accepted_book(int64_t ep,const FIX::Message& m){
        require(type(m)=="W","book marker type");
        Statement q(db,"INSERT OR IGNORE INTO accepted_books SELECT epoch,seq FROM events WHERE epoch=? AND seq=? AND kind='W' AND payload=? AND NOT EXISTS(SELECT 1 FROM epoch_end WHERE epoch=events.epoch)");
        q.num(1,ep);q.num(2,decimal(get(m.getHeader(),34),0));q.text(3,normalized(m));
        require(q.step()==SQLITE_DONE&&sqlite3_changes(db)==1,"book marker");
    }
    // Persist intent BEFORE any future mutation send. Never dispatch or replay here.
    void intent(int64_t ep,const FIX::Message& m){
        auto t=type(m);require(t=="D"||t=="F"||t=="G","intent type");
        auto id=get(m,11);require(identifier(id),"intent id");
        Statement ch(db,"SELECT channel FROM epochs WHERE id=? AND NOT EXISTS(SELECT 1 FROM epoch_end WHERE epoch=epochs.id)");ch.num(1,ep);require(ch.step()==SQLITE_ROW&&ch.col(0)=="T","intent trade epoch");
        std::ostringstream out;fields(out,m,{11,37,41,55,54,40,38,44,59,60,126,7011});
        Statement s(db,"INSERT INTO intents SELECT ?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM intents i LEFT JOIN receipts r ON i.id=r.id WHERE r.id IS NULL)");
        s.text(1,id);s.num(2,ep);s.text(3,t);s.text(4,out.str());require(s.step()==SQLITE_DONE&&sqlite3_changes(db)==1,"unresolved or reused intent");
    }
    // Strict synthetic receipt contract. This is intentionally NOT a real-broker unlock API.
    void confirm_fixture(int64_t ep,const FIX::Message& draft,const FIX::Message& report){
        Statement binding(db,"SELECT v FROM meta WHERE k='binding'");
        require(binding.step()==SQLITE_ROW&&binding.col(0)=="MOCK_LIFECYCLE_FIXTURE","fixture only");
        auto id=get(draft,11),kind=type(draft);auto r=order_row(report);auto e=r.evidence;
        require(r.client==id&&e.pair==get(draft,55),"receipt identity");
        std::ostringstream payload;fields(payload,draft,{11,37,41,55,54,40,38,44,59,60,126,7011});
        Statement i(db,"SELECT kind,payload FROM intents WHERE id=? AND epoch=?");
        i.text(1,id);i.num(2,ep);require(i.step()==SQLITE_ROW&&i.col(0)==kind&&i.col(1)==payload.str(),"receipt intent");
        Statement ev(db,"SELECT payload FROM events WHERE epoch=? AND seq=?");
        ev.num(1,ep);ev.num(2,decimal(get(report.getHeader(),34),0));require(ev.step()==SQLITE_ROW&&ev.col(0)==normalized(report),"receipt not archived");
        if(kind=="D"&&get(draft,40)=="1"){
            require(r.state==OrderState::Filled&&r.side==get(draft,54)&&r.kind=="1"&&e.cumulative==decimal(get(draft,38)),"market fixture ack");
        }else if(kind=="D"||kind=="G"){
            require(r.state==OrderState::Pending&&e.cumulative==0&&e.leaves==decimal(get(draft,38))&&r.kind==get(draft,40)&&r.side==get(draft,54)&&decimal(get(report,44))==decimal(get(draft,44)),"pending fixture ack");
            if(kind=="G")require(e.order==get(draft,37)&&get(report,41)==get(draft,41),"replace fixture identity");
        }else if(kind=="F"){
            require(r.state==OrderState::Canceled&&e.order==get(draft,37)&&get(report,41)==get(draft,41),"cancel fixture ack");
        }else throw std::runtime_error("fixture receipt unsupported");
        Statement put(db,"INSERT INTO receipts VALUES(?,?)");put.text(1,id);put.text(2,std::to_string(ep)+":"+get(report.getHeader(),34)+":"+e.execution);
        require(put.step()==SQLITE_DONE,"fixture receipt");
    }
    // Real broker confirmation remains unqualified.
    int64_t unresolved(){
        Statement q(db,"SELECT COUNT(*) FROM intents i LEFT JOIN receipts r ON i.id=r.id WHERE r.id IS NULL");require(q.step()==SQLITE_ROW,"query");return sqlite3_column_int64(q.p,0);
    }
    int64_t count(){Statement q(db,"SELECT COUNT(*) FROM events");require(q.step()==SQLITE_ROW,"query");return sqlite3_column_int64(q.p,0);}
};
}
