// Standalone offline test, linked only with GXBridges.cpp. Input: test_bridges.snp().
#include "W3DDevice/GameClient/GXBridges.h"
#include <cassert>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <iterator>

int main(int argc, char **argv)
{
	using namespace GXBridges;
	assert(argc == 2 || argc == 3);
	std::ifstream file(argv[1], std::ios::binary);
	std::vector<unsigned char> data((std::istreambuf_iterator<char>(file)), {});
	Chunk c;
	assert(read(data.data(), data.size(), 1, c));
	assert(c.bodies.size() == 1 && c.links.size() == 1);
	assert(c.bodies[0]->id == c.links[0].id);
	assert(!read(data.data(), data.size() - 1, 1, c));
	assert(!read(data.data(), data.size(), 0, c));
	const Placement place = {c.bodies[0], 1280, 1920};
	const auto &p = place.body->axis;
	const Sample &a = p.front(), &b = p.back();
	const float x = a.x + place.ox, y = a.y + place.oy, dx = b.x - a.x, dy = b.y - a.y;
	const auto mesh = build(place, x, y, a.z, x + dx, y + dy, b.z, 11996);
	assert(mesh.id && mesh.vertices.size() % 4 == 0 && !mesh.vertices.empty());
	unsigned asphalt = 0;
	float error = 0;
	for (const Vertex &v : mesh.vertices) {
		assert(std::isfinite(v.x) && std::isfinite(v.y) && std::isfinite(v.z));
		if (v.colour != 0xff50555a) continue;
		++asphalt;
		const float t = ((v.x - x) * dx + (v.y - y) * dy) / (dx * dx + dy * dy);
		const float diff = std::abs(v.z - a.z - (b.z - a.z) * t) / place.body->upm;
		if (diff > error) error = diff;
	}
	assert(asphalt && error < .3f);
	Placement paved = place;
	paved.surface = 4;
	paved.scale = 35.f;
	paved.fraction = .9f;
	const auto asphaltMesh = build(paved, x, y, a.z, x + dx, y + dy, b.z, 11996);
	assert(asphaltMesh.asphalt >= 8 && asphaltMesh.asphalt % 8 == 0);
	for (size_t i = asphaltMesh.vertices.size() - asphaltMesh.asphalt; i < asphaltMesh.vertices.size(); i += 4) {
		const auto *q = &asphaltMesh.vertices[i];
		assert(q[0].u == q[1].u && q[2].u > q[1].u && q[0].v > q[1].v);
		assert(q[0].v < .33f && q[1].v > 0 && q[0].colour == 0xffffffffu);
	}
	if (argc == 3) {
		std::ofstream preview(argv[2]);
		for (const Vertex &v : mesh.vertices)
			preview << v.x - x << " " << v.y - y << " " << v.z - a.z << " " << v.colour << "\n";
		assert(preview.good());
	}
	assert(!build(place, x, y, a.z, x + dx, y + dy, b.z, 4).id);
	const auto back = build(place, x + dx, y + dy, b.z, x, y, a.z, 11996);
	assert(back.id == mesh.id);
	auto bend = std::make_shared<Body>();
	bend->id = 15; bend->width = 28; bend->upm = 4; bend->style = 0;
	for (int k = 0; k <= 50; ++k)
		bend->axis.push_back({float(5*k), 7.f * std::sin(k * .06283185f), 50.f, 12.f, k == 25 ? 1u : 0u});
	const auto curved = build({bend, 0, 0}, 0, 0, 50, 250, 0, 54, 11996);
	bool pier = false, offset = false;
	for (auto &v : curved.vertices) {
		if (v.z == 12) pier = true;
		if (v.colour == 0xff50555a && v.y > 20) offset = true;
	}
	assert(pier && offset);
	std::vector<char> keep = {1, 0, 0, 0, 1};
	keepProfile({0, 1, 2, 3, 4}, {0, 50, 100, 150, 200}, {0, 0, 0, 0, 0}, {0, 2, 4, 2, 0}, keep);
	assert(keep[2] && !keep[1] && !keep[3]);
	for (unsigned style : {Motorway, Ramp, Overpass}) {
		bend->style = style;
		bend->width = 44;
		for (size_t k = 0; k < bend->axis.size(); ++k) bend->axis[k].distance = float(k) * 5;
		const auto span = build({bend, 0, 0}, 0, 0, 50, 250, 0, 54, 11996);
		assert(span.id == 15 && span.vertices.size() % 4 == 0);
		unsigned stripes = 0, cap = 0, barriers = 0;
		for (const Vertex &v : span.vertices) {
			if (v.colour == 0xffe6e5dc) ++stripes;
			if (v.colour == 0xffa2a39b) ++cap;
			if (v.colour == 0xff979f9f) ++barriers;
		}
		assert(cap && barriers && ((stripes > 0) == (style != Ramp)));
	}
	std::printf("SNP fixture: %zu vertices, max deck error %.6f m. Curve, pier, reverse, malformed data OK.\n",
		mesh.vertices.size(), error);
}
