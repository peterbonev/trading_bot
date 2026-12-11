import java.nio.file.*;
import java.util.*;
import java.time.*;
import jdk.jfr.*;
import jdk.jfr.consumer.*;
import java.net.*;
import java.util.stream.*;
/** Metadata only. No packets, payloads, account identifiers, or credentials recorded. */
public final class TransportProbe {
    static Recording recording;
    static Instant begin,end;
    static void start(){
        recording=new Recording();
        for(String event:List.of("jdk.SocketRead","jdk.SocketWrite"))
            recording.enable(event).withThreshold(Duration.ZERO).withoutStackTrace();
        recording.setMaxSize(16*1024*1024);recording.start();
    }
    static String sockets(String phase)throws Exception{
        Set<String> inodes=new HashSet<>();
        try(var fds=Files.list(Path.of("/proc/self/fd"))){
            for(Path p:fds.toList())try{
                String s=Files.readSymbolicLink(p).toString();
                if(s.matches("socket:\\[\\d+\\]"))inodes.add(s.substring(8,s.length()-1));
            }catch(java.io.IOException ignored){}
        }
        StringBuilder out=new StringBuilder();
        for(String family:List.of("tcp","tcp6")){
            for(String line:Files.readAllLines(Path.of("/proc/self/net/"+family)).stream().skip(1).toList()){
                String[] x=line.trim().split("\\s+");
                if(x.length<10||!inodes.contains(x[9]))continue;
                String[] remote=x[2].split(":");int port=Integer.parseInt(remote[1],16);
                if(port==0)continue;
                byte[] addr=HexFormat.of().parseHex(remote[0]);
                for(int i=0;i<addr.length;i+=4){byte a=addr[i],b=addr[i+1];addr[i]=addr[i+3];addr[i+1]=addr[i+2];addr[i+2]=b;addr[i+3]=a;}
                String host=InetAddress.getByAddress(addr).getHostAddress();
                out.append("SOCKET ").append(phase).append(' ').append(family).append(' ').append(host).append(' ').append(port).append(" state=").append(x[3]).append('\n');
            }
        }
        return out.toString();
    }
    static String finish(Path work)throws Exception{
        recording.stop();Path path=work.resolve("transport-private.jfr");recording.dump(path);recording.close();
        var counts=new TreeMap<String,long[]>();
        try(RecordingFile f=new RecordingFile(path)){
            while(f.hasMoreEvents()){
                var e=f.readEvent();String n=e.getEventType().getName();
                if(!n.equals("jdk.SocketRead")&&!n.equals("jdk.SocketWrite"))continue;
                String phase=e.getEndTime().isBefore(begin)?"BEFORE":e.getStartTime().isAfter(end)?"AFTER":"OBSERVATION_OVERLAP";
                String address=Objects.toString(e.getString("address"),"unknown").replaceAll("[^a-fA-F0-9:.%]","_");
                String key=phase+" "+address+" "+e.getInt("port");
                var v=counts.computeIfAbsent(key,k->new long[4]);
                if(n.equals("jdk.SocketRead")){v[0]++;v[1]+=e.getLong("bytesRead");}
                else{v[2]++;v[3]+=e.getLong("bytesWritten");}
            }
        }finally{Files.deleteIfExists(path);}
        StringBuilder out=new StringBuilder("JFR_METADATA phase address port read_events read_bytes write_events write_bytes\n");
        counts.forEach((k,v)->out.append(k).append(' ').append(v[0]).append(' ').append(v[1]).append(' ').append(v[2]).append(' ').append(v[3]).append('\n'));
        return out.toString();
    }
}
