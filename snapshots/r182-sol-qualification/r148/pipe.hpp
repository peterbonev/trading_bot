#pragma once
#include "../r141/journal.hpp"
#include <signal.h>
namespace dukafix {
// Single writer under the existing callback mutex. Nonblocking atomic frames.
// Failure is fatal to the observation cycle; committed journal remains evidence.
class EventPipe {
    int fd;
public:
    explicit EventPipe(int n):fd(n){
        struct stat st{};require(fd>=3&&fstat(fd,&st)==0&&S_ISFIFO(st.st_mode),"private pipe required");
        auto flags=fcntl(fd,F_GETFL);require(flags>=0&&(flags&O_ACCMODE)==O_WRONLY,"write end required");
        require(fcntl(fd,F_SETFL,flags|O_NONBLOCK)==0,"pipe mode");
        require(signal(SIGPIPE,SIG_IGN)!=SIG_ERR,"pipe signal");
    }
    void emit(const std::string& s){
        require(!s.empty()&&s.size()<=480&&s.find_first_of("\r\n")==std::string::npos,"frame bounds");
        auto line=s+"\n";ssize_t n;
        do{n=write(fd,line.data(),line.size());}while(n<0&&errno==EINTR);
        require(n==ssize_t(line.size()),"event pipe unavailable");
    }
};
}
