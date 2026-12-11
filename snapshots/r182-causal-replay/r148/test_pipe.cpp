#include "pipe.hpp"
#include <iostream>
using namespace dukafix;
int checks=0;
void check(bool x){require(x,"assertion");++checks;}
template<class F> void reject(F fn){try{fn();}catch(const std::exception&){++checks;return;}throw std::runtime_error("expected rejection");}
int main(){
    try{
        int p[2];require(::pipe(p)==0,"pipe creation");
        reject([&]{EventPipe bad(p[0]);});reject([&]{EventPipe bad(1);});
        EventPipe writer(p[1]);check((fcntl(p[1],F_GETFL)&O_NONBLOCK)!=0);
        writer.emit("BEGIN F 1");char buf[64];auto n=read(p[0],buf,sizeof(buf));
        check(n==10&&std::string(buf,n)=="BEGIN F 1\n");
        reject([&]{writer.emit("bad\nframe");});reject([&]{writer.emit(std::string(481,'a'));});
        int written=0;bool full=false;
        for(int i=0;i<10000;++i){try{writer.emit(std::string(480,'x'));++written;}catch(const std::runtime_error&){full=true;break;}}
        check(full&&written>0);
        ::close(p[0]);reject([&]{writer.emit("consumer gone");});::close(p[1]);
        std::cout<<"FIX_NONBLOCKING_PIPE_PASS "<<checks<<"\n";return 0;
    }catch(...){std::cerr<<"FIX_PIPE_HOLD\n";return 2;}
}
