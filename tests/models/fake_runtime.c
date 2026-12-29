/* Stands in for ONNX Runtime in a test: it counts the objects that it gave out, and one function fails. */
#include <stdint.h>
#include <stddef.h>

/* Places in the table of functions, as in src/models/runtime.blood. */
enum { MESSAGE = 2, CREATE_ENV = 3, CREATE_OPTIONS = 10, COPY_OPTIONS = 12, SET_THREADS = 24, TENSOR_DATA = 51,
       TENSOR_KIND = 60, TENSOR_RANK = 61, TENSOR_SHAPE = 62, TENSOR_INFO = 65, DESCRIBE_MEMORY = 69, ALLOCATOR = 78,
       RELEASE_ENV = 92, RELEASE_STATUS = 93, RELEASE_MEMORY = 94, RELEASE_INFO = 99, RELEASE_OPTIONS = 100,
       SET_CONFIG = 130, REGISTER_ALLOCATOR = 144 };

static uint64_t failing, held;
static int32_t rank;

static uint64_t make(uint64_t which, uint64_t *out) {
    if (which == failing) return 1;
    held++;
    *out = 1000 + which;
    return 0;
}

static const char *message(uint64_t status) { (void)status; return "it failed"; }
static void release(uint64_t object) { (void)object; held--; }
static void release_status(uint64_t status) { (void)status; }
static uint64_t create_env(int32_t level, const char *name, uint64_t *out) { (void)level; (void)name; return make(CREATE_ENV, out); }
static uint64_t create_options(uint64_t *out) { return make(CREATE_OPTIONS, out); }
static uint64_t copy_options(uint64_t from, uint64_t *out) { (void)from; return make(COPY_OPTIONS, out); }
static uint64_t describe_memory(int32_t a, int32_t b, uint64_t *out) { (void)a; (void)b; return make(DESCRIBE_MEMORY, out); }
static uint64_t register_allocator(uint64_t env, uint64_t memory, uint64_t settings) { (void)env; (void)memory; (void)settings; return failing == REGISTER_ALLOCATOR; }
static uint64_t set_threads(uint64_t options, int32_t n) { (void)options; (void)n; return failing == SET_THREADS; }
static uint64_t set_config(uint64_t options, const char *key, const char *value) { (void)options; (void)key; (void)value; return failing == SET_CONFIG; }
static uint64_t allocator(uint64_t *out) { *out = 1; return failing == ALLOCATOR; }
static uint64_t tensor_info(uint64_t tensor, uint64_t *out) { (void)tensor; return make(TENSOR_INFO, out); }
static uint64_t tensor_kind(uint64_t info, int32_t *out) { (void)info; *out = 1; return 0; }
static uint64_t tensor_rank(uint64_t info, uint64_t *out) { (void)info; *out = (uint64_t)(int64_t)rank; return 0; }
static uint64_t tensor_shape(uint64_t info, int64_t *out, uint64_t n) { (void)info; for (uint64_t i = 0; i < n; i++) out[i] = 1; return 0; }
static uint64_t tensor_data(uint64_t tensor, uint64_t *out) { static float one = 1; (void)tensor; *out = (uint64_t)&one; return 0; }

static const void *const functions[200] = {
    [MESSAGE] = message, [CREATE_ENV] = create_env, [CREATE_OPTIONS] = create_options, [COPY_OPTIONS] = copy_options,
    [SET_THREADS] = set_threads, [TENSOR_DATA] = tensor_data, [TENSOR_KIND] = tensor_kind, [TENSOR_RANK] = tensor_rank,
    [TENSOR_SHAPE] = tensor_shape, [TENSOR_INFO] = tensor_info, [DESCRIBE_MEMORY] = describe_memory, [ALLOCATOR] = allocator,
    [RELEASE_ENV] = release, [RELEASE_STATUS] = release_status, [RELEASE_MEMORY] = release, [RELEASE_INFO] = release,
    [RELEASE_OPTIONS] = release, [SET_CONFIG] = set_config, [REGISTER_ALLOCATOR] = register_allocator,
};

static const void *table(uint32_t version) { (void)version; return functions; }
static const void *const base = table;

/* A runtime of which `which` fails and whose tensors have `sides` sides. With 1 it has no functions at all. */
uint64_t arrange(uint64_t which, int32_t sides) { failing = which; rank = sides; held = 0; return 0; }
uint64_t count_held(void) { return held; }
const void *OrtGetApiBase(void) { return failing == 1 ? NULL : &base; }
