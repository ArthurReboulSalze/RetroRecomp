/* Dense lookup tables in generated C (table slimming, 1.15.0): the C twin of retrorecomp/dense_tables.py, for the emitters
 * that run inside the recompilers. Same rule, same text: tests/test_dense_tables.py compiles this header and compares its
 * output with the Python module's on the same values.
 *
 *   dense_emit(o, "positions", values, n);   writes the declarations and `static inline uint32_t positions_at(uint32_t i)`
 *
 * Flat (one array of the narrowest unsigned type holding every value) or paged (the distinct pages of 2^k entries written once
 * each, end to end, in the order they first appear, and for every page the number of its copy in the narrowest type; no pointer,
 * so no relocation), paged only when it is at most three quarters of the flat size. The output depends only on the values.
 * The file that includes the generated text includes <stdint.h>. */
#ifndef RR_DENSE_TABLE_EMIT_H
#define RR_DENSE_TABLE_EMIT_H

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define DENSE_PAGE_BITS_MIN 6
#define DENSE_PAGE_BITS_MAX 12
#define DENSE_PER_LINE 32u

static const char *dense_type(uint32_t maximum, unsigned *size)
{
    if (maximum <= 0xFFu) { *size = 1; return "uint8_t"; }
    if (maximum <= 0xFFFFu) { *size = 2; return "uint16_t"; }
    *size = 4; return "uint32_t";
}

static uint32_t dense_value(const uint32_t *v, size_t n, size_t i) { return i < n ? v[i] : 0u; }

static uint64_t dense_page_hash(const uint32_t *v, size_t n, size_t first, size_t page)
{
    uint64_t h = 1469598103934665603ULL;
    for (size_t i = first; i < first + page; ++i) { h ^= dense_value(v, n, i); h *= 1099511628211ULL; }
    return h;
}

static int dense_page_equal(const uint32_t *v, size_t n, size_t a, size_t b, size_t page)
{
    for (size_t i = 0; i < page; ++i) if (dense_value(v, n, a + i) != dense_value(v, n, b + i)) return 0;
    return 1;
}

/* For every page the number of its copy (distinct pages numbered in the order they first appear), and in `first` the page that
 * first holds each number; returns the number of distinct pages. `number` and `first` have room for `count` entries. */
static size_t dense_pages(const uint32_t *v, size_t n, unsigned bits, size_t count, size_t *number, size_t *first)
{
    const size_t page = (size_t)1 << bits;
    size_t slots = 16; while (slots < count * 2) slots <<= 1;
    size_t *table = (size_t *)malloc(slots * sizeof *table);
    if (!table) exit(1);
    for (size_t i = 0; i < slots; ++i) table[i] = SIZE_MAX;
    size_t distinct = 0;
    for (size_t p = 0; p < count; ++p) {
        size_t s = (size_t)dense_page_hash(v, n, p * page, page) & (slots - 1);
        while (table[s] != SIZE_MAX && !dense_page_equal(v, n, first[number[table[s]]] * page, p * page, page)) s = (s + 1) & (slots - 1);
        if (table[s] == SIZE_MAX) { table[s] = p; first[distinct] = p; number[p] = distinct++; }
        else number[p] = number[table[s]];
    }
    free(table);
    return distinct;
}

static void dense_line(FILE *o, size_t i, uint32_t value)
{
    if (i) fputs(i % DENSE_PER_LINE ? "," : ",\n", o);
    fprintf(o, "%u", value);
}

static void dense_emit(FILE *o, const char *name, const uint32_t *v, size_t n)
{
    uint32_t maximum = 0;
    for (size_t i = 0; i < n; ++i) if (v[i] > maximum) maximum = v[i];
    unsigned size, isize;
    const char *type = dense_type(maximum, &size);
    const size_t flat = (n ? n : 1) * size;
    size_t best = flat; unsigned best_bits = 0;
    for (unsigned bits = DENSE_PAGE_BITS_MIN; bits <= DENSE_PAGE_BITS_MAX; ++bits) {
        if (n <= ((size_t)2 << bits)) break;
        const size_t count = (n + ((size_t)1 << bits) - 1) >> bits;
        size_t *number = (size_t *)malloc(count * sizeof *number), *first = (size_t *)malloc(count * sizeof *first);
        if (!number || !first) exit(1);
        const size_t distinct = dense_pages(v, n, bits, count, number, first);
        dense_type((uint32_t)(distinct - 1), &isize);
        const size_t total = distinct * ((size_t)size << bits) + count * isize;
        free(number); free(first);
        if (total < best) { best = total; best_bits = bits; }
    }
    if (best_bits && 4 * best > 3 * flat) best_bits = 0;
    if (!best_bits) {
        fprintf(o, "static const %s %s[%zu]={\n", type, name, n ? n : 1);
        if (n) for (size_t i = 0; i < n; ++i) dense_line(o, i, v[i]); else fputs("0", o);
        fprintf(o, "\n};\nstatic inline uint32_t %s_at(uint32_t i){return %s[i];}\n", name, name);
        return;
    }
    const size_t page = (size_t)1 << best_bits, count = (n + page - 1) >> best_bits;
    size_t *number = (size_t *)malloc(count * sizeof *number), *first = (size_t *)malloc(count * sizeof *first);
    if (!number || !first) exit(1);
    const size_t distinct = dense_pages(v, n, best_bits, count, number, first);
    const char *itype = dense_type((uint32_t)(distinct - 1), &isize);
    fprintf(o, "static const %s %s_data[%zu]={\n", type, name, distinct * page);
    for (size_t d = 0, i = 0; d < distinct; ++d)
        for (size_t k = 0; k < page; ++k, ++i) dense_line(o, i, dense_value(v, n, first[d] * page + k));
    fprintf(o, "\n};\nstatic const %s %s_index[%zu]={\n", itype, name, count);
    for (size_t p = 0; p < count; ++p) dense_line(o, p, (uint32_t)number[p]);
    fprintf(o, "\n};\nstatic inline uint32_t %s_at(uint32_t i){return %s_data[((uint32_t)%s_index[i>>%u]<<%u)|(i&%zuu)];}\n",
            name, name, name, best_bits, best_bits, page - 1);
    free(number); free(first);
}

#endif
