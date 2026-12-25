"""Draws the simulated stage with OpenGL: for the window and as the picture of the camera."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PySide6.QtCore import QSize
from PySide6.QtGui import (
    QImage,
    QMatrix4x4,
    QOffscreenSurface,
    QOpenGLContext,
    QSurfaceFormat,
    QVector3D,
)
from PySide6.QtOpenGL import (
    QOpenGLBuffer,
    QOpenGLFramebufferObject,
    QOpenGLFramebufferObjectFormat,
    QOpenGLFunctions_4_1_Core,
    QOpenGLShader,
    QOpenGLShaderProgram,
    QOpenGLTexture,
    QOpenGLVertexArrayObject,
)
from shiboken6 import VoidPtr

from halo.tools.stage.geometry import PICTURE_HEIGHT, PICTURE_WIDTH, STAGE_HEIGHT, Camera
from halo.tools.stage.shapes import (
    CAMERA_BODY,
    FIGURES,
    HEAD_BASE,
    HEAD_LAMP,
    HEAD_LENS,
    HEAD_YOKE,
    STANDING,
    Floats,
    Triple,
    hall,
    load_figure,
)
from halo.tools.stage.simulation import Head, Person, Simulation

type Matrix = NDArray[np.float64]

_FLOAT = 0x1406
_UNSIGNED_INT = 0x1405
_TRIANGLES = 0x0004
_DEPTH_TEST = 0x0B71
_COLOUR_AND_DEPTH = 0x4000 | 0x0100
_FRAMEBUFFER = 0x8D40
_TEXTURE_2D = 0x0DE1
_TEXTURE0 = 0x84C0
_RGBA16F = 0x881A
_VERTEX_BYTES = 32

_VERTEX = """#version 410 core
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 place;
uniform mat4 model;
uniform mat4 camera;
out vec3 world;
out vec3 facing;
out vec2 spot;
void main() {
    vec4 at = model * vec4(position, 1);
    world = at.xyz;
    facing = mat3(model) * normal;
    spot = place;
    gl_Position = camera * at;
}
"""

# The brightness of a wash: 7000 lux at 5 m with 6°, less with a wider beam, which spreads the light
# over a larger area. EXPOSURE makes a wash on a person clearly brighter than the work light.
_LIGHTS = """
const int HEADS = 2;
const float CANDELA = 175000.0;
const float EXPOSURE = 0.0022;
uniform vec3 lamp[HEADS];
uniform vec3 aim[HEADS];
uniform float half_angle[HEADS];
uniform float dimmer[HEADS];

float beam(int i, vec3 at) {
    vec3 way = at - lamp[i];
    float distance = length(way);
    float angle = acos(clamp(dot(way / distance, aim[i]), -1, 1));
    float inside = 1 - smoothstep(0.8, 1.05, angle / half_angle[i]);
    float narrow = radians(3.0) / half_angle[i];
    float power = dimmer[i] * inside * CANDELA * EXPOSURE * narrow * narrow;
    return power / max(distance * distance, 0.1);
}
"""

_SURFACE = (
    "#version 410 core\n"
    + _LIGHTS
    + """
in vec3 world;
in vec3 facing;
in vec2 spot;
uniform vec3 eye;
uniform vec3 colour;
uniform bool has_texture;
uniform sampler2D picture;
uniform float work_light;
uniform float glow;
out vec4 result;
void main() {
    vec3 base = has_texture ? pow(texture(picture, spot).rgb, vec3(2.2)) : colour;
    vec3 n = normalize(facing);
    float front = max(dot(n, vec3(0.3, -0.8, 0.5)), 0);
    float light = work_light * (0.35 + 0.35 * max(n.z, 0) + 0.3 * front);
    for (int i = 0; i < HEADS; i++)
        light += beam(i, world) * max(dot(n, normalize(lamp[i] - world)), 0);
    result = vec4(base * light + glow, distance(eye, world));
}
"""
)

_FULL_SCREEN = """#version 410 core
out vec2 at;
void main() {
    at = vec2(gl_VertexID == 1 ? 2 : 0, gl_VertexID == 2 ? 2 : 0);
    gl_Position = vec4(at * 2 - 1, 0, 1);
}
"""

# Adds the light beams in the haze: along the line of sight, sum up the light inside each cone.
_FINISH = (
    "#version 410 core\n"
    + _LIGHTS
    + """
const int STEPS = 12;
in vec2 at;
uniform sampler2D scene;
uniform mat4 back;
uniform vec3 eye;
uniform float haze;
uniform float noise;
uniform float seed;
out vec4 result;

float shine(int i, vec3 way, float end) {
    if (dimmer[i] <= 0) return 0;
    float c = cos(min(half_angle[i] * 1.05, 1.5));
    vec3 v = eye - lamp[i];
    float rd = dot(way, aim[i]), vd = dot(v, aim[i]);
    float a = rd * rd - c * c;
    float b = rd * vd - dot(way, v) * c * c;
    float d = b * b - a * (vd * vd - dot(v, v) * c * c);
    if (d < 0 || abs(a) < 1e-6) return 0;
    float t1 = (-b - sqrt(d)) / a, t2 = (-b + sqrt(d)) / a;
    float near = min(t1, t2), far = max(t1, t2);
    if (a > 0) {  // The line of sight runs along the beam or against it.
        if (rd > 0) { near = far; far = end; } else { far = near; near = 0; }
    }
    near = max(near, 0);
    far = min(far, end);
    if (far <= near) return 0;
    float sum = 0;
    for (int k = 0; k < STEPS; k++)
        sum += beam(i, eye + way * mix(near, far, (k + 0.5) / STEPS));
    return min(sum / STEPS * (far - near), 60);
}

float random(vec2 place) {
    return fract(sin(dot(place, vec2(12.9898, 78.233)) + seed) * 43758.5453);
}

void main() {
    vec4 seen = texture(scene, at);
    vec4 far = back * vec4(at * 2 - 1, 1, 1);
    vec3 way = normalize(far.xyz / far.w - eye);
    vec3 light = seen.rgb;
    for (int i = 0; i < HEADS; i++)
        light += haze * vec3(1.0, 0.95, 0.85) * shine(i, way, seen.a);
    light = 1 - exp(-1.6 * light);
    light = pow(light, vec3(1 / 2.2));
    light += noise * (random(gl_FragCoord.xy) + random(gl_FragCoord.yx + 7) - 1);
    result = vec4(light, 1);
}
"""
)


class RendererError(Exception):
    """This computer cannot draw the stage."""


def use_opengl() -> None:
    """Ask Qt for the OpenGL version that is needed. Call it before the application is created."""
    wanted = QSurfaceFormat()
    wanted.setVersion(4, 1)
    wanted.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    wanted.setDepthBufferSize(24)
    QSurfaceFormat.setDefaultFormat(wanted)


@dataclass(frozen=True, eq=False)
class Look:
    """From where to look, and how the picture appears."""

    view: Matrix
    projection: Matrix
    work_light: float = 0.35
    """Light on the stage without the moving heads."""
    haze: float = 0.012
    noise: float = 0.0

    @property
    def eye(self) -> Matrix:
        return -self.view[:3, :3].T @ self.view[:3, 3]


class _Program:
    """Runs on the graphics card."""

    def __init__(self, vertex: str, fragment: str) -> None:
        self._program = QOpenGLShaderProgram()
        kind = QOpenGLShader.ShaderTypeBit
        if not (
            self._program.addShaderFromSourceCode(kind.Vertex, vertex)
            and self._program.addShaderFromSourceCode(kind.Fragment, fragment)
            and self._program.link()
        ):
            raise RendererError(self._program.log())
        self._places: dict[str, int] = {}

    def bind(self) -> None:
        self._program.bind()

    def release(self) -> None:
        self._program.release()

    def set(self, name: str, value: float | QVector3D | QMatrix4x4) -> None:
        """An `int` for truth values and textures, a `float` for numbers. Bind it before."""
        if name not in self._places:
            self._places[name] = self._program.uniformLocation(name)
        place = self._places[name]
        if isinstance(value, int):
            self._program.setUniformValue1i(place, value)
        elif isinstance(value, float):
            self._program.setUniformValue1f(place, value)
        else:
            self._program.setUniformValue(place, value)


class _Mesh:
    """Vertices in the memory of the graphics card."""

    def __init__(
        self,
        gl: QOpenGLFunctions_4_1_Core,
        vertices: Floats,
        triangles: QOpenGLBuffer | None = None,
    ) -> None:
        self._gl = gl
        self._count = len(vertices)
        self._triangles = triangles
        self._array = QOpenGLVertexArrayObject()
        self._array.create()
        self._array.bind()
        self._buffer = QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
        self._buffer.create()
        self._buffer.bind()
        self._buffer.allocate(vertices.tobytes(), vertices.nbytes)
        for index, (size, offset) in enumerate(((3, 0), (3, 12), (2, 24))):
            gl.glEnableVertexAttribArray(index)
            gl.glVertexAttribPointer(index, size, _FLOAT, 0, _VERTEX_BYTES, _pointer(offset))
        if triangles is not None:
            triangles.bind()
            self._count = triangles.size() // 4
        self._array.release()

    def draw(self) -> None:
        self._array.bind()
        if self._triangles is None:
            self._gl.glDrawArrays(_TRIANGLES, 0, self._count)
        else:
            self._gl.glDrawElements(_TRIANGLES, self._count, _UNSIGNED_INT, _pointer(0))
        self._array.release()


class _Figure:
    def __init__(self, gl: QOpenGLFunctions_4_1_Core, name: str) -> None:
        figure = load_figure(name)
        self._stride = figure.stride
        self._triangles = QOpenGLBuffer(QOpenGLBuffer.Type.IndexBuffer)
        self._triangles.create()
        self._triangles.bind()
        self._triangles.allocate(figure.triangles.tobytes(), figure.triangles.nbytes)
        self._poses = [_Mesh(gl, pose, self._triangles) for pose in figure.poses]
        self.texture = QOpenGLTexture(QImage(str(figure.texture)))
        self.texture.setMinMagFilters(
            QOpenGLTexture.Filter.LinearMipMapLinear, QOpenGLTexture.Filter.Linear
        )

    def draw(self, person: Person) -> None:
        pose = STANDING
        if person.is_walking:
            pose = int(person.walked / self._stride * STANDING) % STANDING
        self._poses[pose].draw()


class Renderer:
    """Needs a current OpenGL context, always the same one."""

    def __init__(self) -> None:
        self._gl = QOpenGLFunctions_4_1_Core()
        context = QOpenGLContext.currentContext()
        if (
            not context
            or context.format().version() < (4, 1)
            or not self._gl.initializeOpenGLFunctions()
        ):
            raise RendererError("OpenGL 4.1 is not available")
        self._surface = _Program(_VERTEX, _SURFACE)
        self._finish = _Program(_FULL_SCREEN, _FINISH)
        self._hall = [(_Mesh(self._gl, part.vertices), part.colour) for part in hall()]
        self._base, self._yoke, self._lamp, self._lens, self._camera = (
            _Mesh(self._gl, shape)
            for shape in (HEAD_BASE, HEAD_YOKE, HEAD_LAMP, HEAD_LENS, CAMERA_BODY)
        )
        self._figures = [_Figure(self._gl, name) for name in FIGURES]
        self._empty = QOpenGLVertexArrayObject()
        self._empty.create()
        self._picture: QOpenGLFramebufferObject | None = None
        self._scenes: dict[tuple[int, int], QOpenGLFramebufferObject] = {}
        self._seed = 0.0

    def draw(
        self,
        simulation: Simulation,
        camera: Camera,
        look: Look,
        size: tuple[int, int],
        target: int,
        hide_camera: bool = False,
    ) -> None:
        """Draw into the framebuffer `target`, which has this size in pixels."""
        gl = self._gl
        scene = self._scene_for(size)
        scene.bind()
        gl.glViewport(0, 0, *size)
        gl.glEnable(_DEPTH_TEST)
        gl.glClearColor(0.0, 0.0, 0.0, 60.0)  # Alpha is the distance: nothing for 60 m.
        gl.glClear(_COLOUR_AND_DEPTH)
        program = self._surface
        program.bind()
        _set_lights(program, simulation.heads)
        combined = look.projection @ look.view
        program.set("camera", _matrix(combined))
        program.set("eye", QVector3D(*look.eye.tolist()))
        program.set("work_light", look.work_light)
        program.set("glow", 0.0)
        for mesh, colour in self._hall:
            self._draw(mesh, colour, np.eye(4))
        for head in simulation.heads:
            self._draw_head(head)
        if not hide_camera:
            place = np.eye(4)
            place[:3, :3] = camera.view[:3, :3].T
            place[:3, 3] = camera.position
            self._draw(self._camera, (0.5, 0.1, 0.1), place)
        self._draw_persons(simulation.persons)

        gl.glBindFramebuffer(_FRAMEBUFFER, target)
        gl.glDisable(_DEPTH_TEST)
        program = self._finish
        program.bind()
        _set_lights(program, simulation.heads)
        gl.glActiveTexture(_TEXTURE0)
        gl.glBindTexture(_TEXTURE_2D, scene.texture())
        program.set("scene", 0)
        program.set("back", _matrix(np.linalg.inv(combined)))
        program.set("eye", QVector3D(*look.eye.tolist()))
        program.set("haze", look.haze)
        program.set("noise", look.noise)
        self._seed = (self._seed + 0.7319) % 6.28
        program.set("seed", self._seed)
        self._empty.bind()
        gl.glDrawArrays(_TRIANGLES, 0, 3)
        self._empty.release()
        program.release()

    def camera_picture(
        self, simulation: Simulation, camera: Camera, work_light: float
    ) -> NDArray[np.uint8]:
        """What the camera sees, in blue, green and red. It has noise like that of a real one."""
        size = (PICTURE_WIDTH, PICTURE_HEIGHT)
        if self._picture is None:
            self._picture = QOpenGLFramebufferObject(QSize(*size))
        look = Look(camera.view, camera.projection, work_light, noise=0.012)
        self.draw(simulation, camera, look, size, self._picture.handle(), hide_camera=True)
        image = self._picture.toImage().convertToFormat(QImage.Format.Format_BGR888)
        rows = np.frombuffer(image.constBits(), np.uint8).reshape(size[1], image.bytesPerLine())
        return rows[:, : size[0] * 3].reshape(size[1], size[0], 3).copy()

    def _scene_for(self, size: tuple[int, int]) -> QOpenGLFramebufferObject:
        if size not in self._scenes:
            # Keep the one of the camera and the current one of the window.
            kept = (PICTURE_WIDTH, PICTURE_HEIGHT)
            self._scenes = {key: value for key, value in self._scenes.items() if key == kept}
            form = QOpenGLFramebufferObjectFormat()
            form.setAttachment(QOpenGLFramebufferObject.Attachment.Depth)
            form.setInternalTextureFormat(_RGBA16F)
            self._scenes[size] = QOpenGLFramebufferObject(QSize(*size), form)
        return self._scenes[size]

    def _draw(self, mesh: _Mesh, colour: Triple, model: Matrix) -> None:
        self._surface.set("has_texture", 0)
        self._surface.set("colour", QVector3D(*colour))
        self._surface.set("model", _matrix(model))
        mesh.draw()

    def _draw_head(self, head: Head) -> None:
        base = np.eye(4)
        base[:3, 3] = head.position
        # A positive pan turns to the right, which is clockwise from above.
        yoke = base @ _turn(2, -head.pan)
        lamp = yoke @ _turn(0, head.tilt)
        self._draw(self._base, (0.05, 0.05, 0.05), base)
        self._draw(self._yoke, (0.05, 0.05, 0.05), yoke)
        self._draw(self._lamp, (0.07, 0.07, 0.07), lamp)
        self._surface.set("glow", 3 * head.dimmer)
        self._draw(self._lens, (0.3, 0.3, 0.3), lamp)
        self._surface.set("glow", 0.0)

    def _draw_persons(self, persons: Sequence[Person]) -> None:
        program = self._surface
        program.set("has_texture", 1)
        program.set("picture", 0)
        for person, figure in zip(persons, self._figures, strict=False):
            model = _turn(2, -person.heading)
            model[:3, 3] = person.x, person.y, STAGE_HEIGHT
            program.set("model", _matrix(model))
            figure.texture.bind(0)
            figure.draw(person)
            figure.texture.release(0)


class OffscreenRenderer:
    """Draws the picture of the camera without a window. Needs an application object of Qt."""

    def __init__(self) -> None:
        self._surface = QOffscreenSurface()
        self._surface.create()
        self._context = QOpenGLContext()
        if not self._context.create() or not self._context.makeCurrent(self._surface):
            raise RendererError("OpenGL is not available")
        self._renderer = Renderer()

    def camera_picture(
        self, simulation: Simulation, camera: Camera, work_light: float = 0.35
    ) -> NDArray[np.uint8]:
        self._context.makeCurrent(self._surface)
        return self._renderer.camera_picture(simulation, camera, work_light)


def _set_lights(program: _Program, heads: Sequence[Head]) -> None:
    for i, head in enumerate(heads):
        program.set(f"lamp[{i}]", QVector3D(*head.position.tolist()))
        program.set(f"aim[{i}]", QVector3D(*head.direction.tolist()))
        program.set(f"half_angle[{i}]", math.radians(head.zoom / 2))
        program.set(f"dimmer[{i}]", head.dimmer)


def _pointer(offset: int) -> Any:
    """PySide only accepts a `VoidPtr`, but its type stubs say `int`."""
    return VoidPtr(offset)


def _matrix(matrix: Matrix) -> QMatrix4x4:
    return QMatrix4x4(matrix.flatten().tolist())


def _turn(axis: int, degrees: float) -> Matrix:
    """Turn around x (0) or z (2), counterclockwise as seen from its tip."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    first, second = (axis + 1) % 3, (axis + 2) % 3
    matrix = np.eye(4)
    matrix[first, first] = matrix[second, second] = c
    matrix[first, second], matrix[second, first] = -s, s
    return matrix
