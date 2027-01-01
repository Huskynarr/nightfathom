/* Stand-in for Microsoft's libk4a with the same functions and types, for tests without a camera.
   The environment variable FAKE_K4A plays problems: none, locked, headless, silent. */
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct { /* k4a_device_configuration_t in k4atypes.h */
    int color_format, color_resolution, depth_mode, camera_fps;
    bool synchronized_images_only;
    int32_t depth_delay_off_color_usec;
    int wired_sync_mode;
    uint32_t subordinate_delay_off_master_usec;
    bool disable_streaming_indicator;
} configuration;

enum { WIDTH = 320, HEIGHT = 288, STRIDE = 2 * WIDTH + 64 };
static int device, started, open_handles;

static bool plays(const char *problem) { return getenv("FAKE_K4A") && !strcmp(getenv("FAKE_K4A"), problem); }

int fake_open_handles(void) { return open_handles; }
uint32_t k4a_device_get_installed_count(void) { return plays("none") ? 0 : 1; }
int k4a_device_open(uint32_t index, void **handle) {
    if (index || plays("locked")) return 1;
    open_handles++;
    *handle = &device;
    return 0;
}
void k4a_device_close(void *handle) { open_handles -= handle == &device; }
int k4a_device_start_cameras(void *handle, const configuration *c) {
    started = handle == &device && !plays("headless") && !c->color_resolution && c->depth_mode == 1 && !c->camera_fps
        && !c->synchronized_images_only && !c->depth_delay_off_color_usec && !c->wired_sync_mode
        && !c->subordinate_delay_off_master_usec && c->disable_streaming_indicator;
    return !started;
}
void k4a_device_stop_cameras(void *handle) { started = 0; }
int k4a_device_get_capture(void *handle, void **capture, int32_t timeout) {
    if (!started || plays("silent")) return 2;
    open_handles++;
    *capture = malloc(1);
    return 0;
}
void *k4a_capture_get_depth_image(void *capture) {
    uint8_t *image = malloc(STRIDE * HEIGHT);
    memset(image, 0xff, STRIDE * HEIGHT); /* the edge behind each row must not be read */
    for (int y = 0; y < HEIGHT; y++)
        for (int x = 0; x < WIDTH; x++) ((uint16_t *)(image + y * STRIDE))[x] = 1000 + 2 * y + x;
    open_handles++;
    return image;
}
void k4a_capture_release(void *capture) { open_handles--; free(capture); }
uint8_t *k4a_image_get_buffer(void *image) { return image; }
int k4a_image_get_width_pixels(void *image) { return WIDTH; }
int k4a_image_get_height_pixels(void *image) { return HEIGHT; }
int k4a_image_get_stride_bytes(void *image) { return STRIDE; }
void k4a_image_release(void *image) { open_handles--; free(image); }
