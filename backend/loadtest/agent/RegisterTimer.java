import java.lang.classfile.*;
import java.lang.classfile.instruction.InvokeInstruction;
import java.lang.constant.*;
import java.lang.instrument.*;
import java.security.ProtectionDomain;
import static java.lang.constant.ConstantDescs.*;

/** Loaded only by the external diagnosis runner. Times calls completed or interrupted by an exception in register. */
public class RegisterTimer {
    private static final ClassDesc SYSTEM = ClassDesc.of("java.lang.System");
    private static final ClassDesc SELF = ClassDesc.of("RegisterTimer");
    private static final String SERVICE = "com/project/ticket/domain/queue/service/QueueService";

    public static void record(long concert, long user, long lookup, long concertLookup, long lua) {
        System.out.println("REGISTER_DIAG " + concert + " " + user + " " + lookup + " " + concertLookup + " " + lua);
    }

    public static void failed(long concert, long user, long lookup, long concertLookup, long lua,
                              int running, long start, long end) {
        long elapsed = end - start;
        record(concert, user, running == 1 ? elapsed : lookup,
            running == 2 ? elapsed : concertLookup, running == 3 ? elapsed : lua);
    }

    public static void premain(String args, Instrumentation instrumentation) {
        String mode = System.getProperty("loadtest.register");
        if (mode == null) return;
        boolean skip = mode.equals("skip-db");
        if (!skip && !mode.equals("baseline")) throw new IllegalArgumentException(mode);
        instrumentation.addTransformer(new ClassFileTransformer() {
            public byte[] transform(ClassLoader loader, String name, Class<?> type, ProtectionDomain domain, byte[] bytes) {
                if (!SERVICE.equals(name)) return null;
                ClassFile cf = ClassFile.of();
                var model = cf.parse(bytes);
                return cf.transformClass(model, (cb, e) -> {
                    if (!(e instanceof MethodModel method) || !method.methodName().equalsString("register")) {
                        cb.with(e);
                        return;
                    }
                    // status has the same arguments and response construction, with only a Redis lookup.
                    var source = skip ? model.methods().stream().filter(m -> m.methodName().equalsString("status")
                        && m.methodType().equals(method.methodType())).findFirst().orElseThrow() : method;
                    cb.transformMethod(method, (mb, item) -> {
                        if (item instanceof CodeModel) mb.transformCode(source.code().orElseThrow(), timer(skip));
                        else mb.with(item);
                    });
                });
            }
        });
    }

    static CodeTransform timer(boolean skip) {
        return new CodeTransform() {
            int start, user, concert, lua, running;
            Label begin;
            public void atStart(CodeBuilder b) {
                start = b.allocateLocal(TypeKind.LONG);
                user = b.allocateLocal(TypeKind.LONG);
                concert = b.allocateLocal(TypeKind.LONG);
                lua = b.allocateLocal(TypeKind.LONG);
                running = b.allocateLocal(TypeKind.INT);
                b.iconst_0().istore(running).lconst_0().lstore(start).ldc(-1L).lstore(lua);
                b.ldc(-1L).lstore(user).ldc(-1L).lstore(concert);
                begin = b.newBoundLabel();
            }
            public void accept(CodeBuilder b, CodeElement e) {
                if (e instanceof InvokeInstruction call) {
                    String name = call.name().stringValue();
                    int slot = switch (name) {
                        case "requireUser" -> user;
                        case "findById" -> concert;
                        case "register", "status" -> lua;
                        default -> -1;
                    };
                    if (slot >= 0) {
                        b.ldc(slot == user ? 1 : slot == concert ? 2 : 3).istore(running);
                        b.invokestatic(SYSTEM, "nanoTime", MethodTypeDesc.of(CD_long)).lstore(start);
                        if (skip && slot == lua) b.invokevirtual(call.owner().asSymbol(), "register", call.typeSymbol());
                        else b.with(e);
                        b.invokestatic(SYSTEM, "nanoTime", MethodTypeDesc.of(CD_long)).lload(start).lsub().lstore(slot);
                        b.iconst_0().istore(running);
                        return;
                    }
                }
                if (e instanceof java.lang.classfile.instruction.ReturnInstruction) {
                    b.lload(1).lload(3).lload(user).lload(concert).lload(lua)
                        .invokestatic(SELF, "record", MethodTypeDesc.of(CD_void, CD_long, CD_long, CD_long, CD_long, CD_long));
                }
                b.with(e);
            }
            public void atEnd(CodeBuilder b) {
                Label end = b.newBoundLabel();
                b.exceptionCatchAll(begin, end, end).invokestatic(SYSTEM, "nanoTime", MethodTypeDesc.of(CD_long));
                int stopped = b.allocateLocal(TypeKind.LONG);
                b.lstore(stopped).lload(1).lload(3).lload(user).lload(concert).lload(lua)
                    .iload(running).lload(start).lload(stopped)
                    .invokestatic(SELF, "failed", MethodTypeDesc.of(CD_void, CD_long, CD_long, CD_long, CD_long,
                        CD_long, CD_int, CD_long, CD_long)).athrow();
            }
        };
    }
}
