/* See m68000_board_observe.h. MIT, Retro-Recomp. */
#include "m68000_board_observe.h"
#include <string.h>

void rr_observed_init(RrObserved *store,RrObservedRow *rows,unsigned capacity) {
    memset(store,0,sizeof *store);
    memset(rows,0,capacity*sizeof *rows);
    store->rows=rows;store->capacity=capacity;
}
static uint32_t hash(uint32_t region,uint32_t offset,const uint16_t *words,unsigned count) {
    uint32_t h=2166136261u;
    h=(h^region)*16777619u;h=(h^(offset>>1))*16777619u;
    for(unsigned i=0;i<count;++i)h=(h^words[i])*16777619u;
    return h^(h>>15);
}
void rr_board_observe(RrObserved *store,uint32_t pc,int (*location)(uint32_t,RrBoardCode*),int (*live_word)(uint32_t,uint16_t*)) {
    RrBoardCode code;uint16_t words[RR_OBSERVED_WORDS]={0};unsigned count=0;
    if((pc&1u) || !location(pc&0xffffffu,&code) || !code.region) {++store->nowhere;return;}
    while(count<RR_OBSERVED_WORDS && 2u*count+2u<=code.available && live_word((pc+2u*count)&0xffffffu,&words[count]))++count;
    if(!count) {++store->nowhere;return;}
    const unsigned mask=store->capacity-1u;
    for(unsigned at=hash(code.region,code.offset,words,count)&mask,tried=0;tried<store->capacity;at=(at+1u)&mask,++tried) {
        RrObservedRow *row=&store->rows[at];
        if(!row->region) {
            if(store->used>=store->capacity-store->capacity/4u)break;
            row->region=code.region;row->offset=code.offset;row->count=(uint8_t)count;row->times=1;
            memcpy(row->words,words,sizeof words);++store->used;
            return;
        }
        if(row->region==code.region && row->offset==code.offset && row->count==count && !memcmp(row->words,words,sizeof words)) {++row->times;return;}
    }
    ++store->not_kept;
}
static int before(const RrObservedRow *a,const RrObservedRow *b) {
    if(a->region!=b->region)return a->region<b->region;
    if(a->offset!=b->offset)return a->offset<b->offset;
    for(unsigned i=0;i<RR_OBSERVED_WORDS;++i)if(a->words[i]!=b->words[i])return a->words[i]<b->words[i];
    return a->count<b->count;
}
void rr_observed_write(const RrObserved *store,FILE *file) {
    const RrObservedRow *last=NULL;
    fputs("{\"rows\":[",file);
    for(unsigned n=0;n<store->used;++n) {            /* the rows in order, whatever the process that filled the store: no copy, no sort in place */
        const RrObservedRow *next=NULL;
        for(unsigned i=0;i<store->capacity;++i) {
            const RrObservedRow *row=&store->rows[i];
            if(row->region && (!last || before(last,row)) && (!next || before(row,next)))next=row;
        }
        if(!next)break;
        fprintf(file,"%s{\"region\":%u,\"offset\":%u,\"words\":\"",n?",":"",(unsigned)next->region,(unsigned)next->offset);
        for(unsigned i=0;i<next->count;++i)fprintf(file,"%04x",next->words[i]);
        fprintf(file,"\",\"times\":%llu}",(unsigned long long)next->times);
        last=next;
    }
    fprintf(file,"],\"not_kept\":%llu,\"nowhere\":%llu}\n",(unsigned long long)store->not_kept,(unsigned long long)store->nowhere);
}
void rr_observed_each(const RrObserved *store,uint32_t first,uint32_t last,void (*row)(void*,uint32_t,uint32_t,const uint8_t*,unsigned),void *context) {
    for(unsigned n=0;n<store->capacity;++n) {
        const RrObservedRow *one=&store->rows[n];
        if(!one->region || one->region<first || one->region>last)continue;
        uint8_t bytes[2*RR_OBSERVED_WORDS];
        for(unsigned i=0;i<one->count;++i) {bytes[2*i]=(uint8_t)(one->words[i]>>8);bytes[2*i+1]=(uint8_t)one->words[i];}
        row(context,one->region,one->offset,bytes,2u*one->count);
    }
}
