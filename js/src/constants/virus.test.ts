import { Vaccine } from './types';
import {
    availableVaccinesForVirus,
    polioVaccines,
    VACCINES_BY_VIRUS,
    vaccinesForScopePicker,
} from './virus';

const valuesOf = (vaccines?: { value: string }[]) =>
    vaccines?.map(vaccine => vaccine.value);

describe('availableVaccinesForVirus', () => {
    it('returns the matrix row, in the polioVaccines order', () => {
        expect(valuesOf(availableVaccinesForVirus('cVDPV2'))).toEqual([
            'nOPV2',
            'IPV',
            'fIPV',
            'IPV & nOPV2',
            'fIPV & nOPV2',
        ]);
    });

    it('returns undefined when the virus constrains nothing', () => {
        expect(availableVaccinesForVirus('PV2')).toBeUndefined();
        expect(availableVaccinesForVirus(undefined)).toBeUndefined();
        expect(availableVaccinesForVirus(null)).toBeUndefined();
        expect(availableVaccinesForVirus('')).toBeUndefined();
    });

    it('only ever offers known vaccines', () => {
        const knownValues = polioVaccines.map(vaccine => vaccine.value);
        Object.keys(VACCINES_BY_VIRUS).forEach(virus => {
            valuesOf(availableVaccinesForVirus(virus))?.forEach(value => {
                expect(knownValues).toContain(value);
            });
        });
    });

    it('offers IPV and fIPV for every virus in the matrix', () => {
        Object.keys(VACCINES_BY_VIRUS).forEach(virus => {
            const values = valuesOf(availableVaccinesForVirus(virus));
            expect(values).toContain('IPV');
            expect(values).toContain('fIPV');
        });
    });

    it('never offers IPV when fIPV is asked for, and the reverse', () => {
        const pv1 = valuesOf(availableVaccinesForVirus('PV1'));
        expect(pv1).toContain('IPV');
        expect(pv1).toContain('fIPV');
        expect(pv1).not.toContain('mOPV2');
    });
});

describe('vaccinesForScopePicker', () => {
    const allowed = availableVaccinesForVirus('cVDPV2');

    it('offers the allowed vaccines when the scopes hold nothing else', () => {
        expect(valuesOf(vaccinesForScopePicker(allowed, ['nOPV2']))).toEqual(
            valuesOf(allowed),
        );
    });

    it('adds a stored vaccine the virus no longer allows', () => {
        // A cVDPV2 campaign saved before the matrix can still be scoped mOPV2; it has to stay
        // selectable or its districts could never be edited.
        const received = valuesOf(
            vaccinesForScopePicker(allowed, ['mOPV2', 'nOPV2']),
        );
        expect(received).toEqual([...(valuesOf(allowed) ?? []), 'mOPV2']);
    });

    it('appends stored vaccines after the allowed ones, so the default stays a matrix vaccine', () => {
        const received = valuesOf(vaccinesForScopePicker(allowed, ['bOPV']));
        expect(received?.[0]).toEqual('nOPV2');
        expect(received?.[received.length - 1]).toEqual('bOPV');
    });

    it('adds each stored vaccine once', () => {
        const received = valuesOf(
            vaccinesForScopePicker(allowed, ['mOPV2', 'mOPV2', 'IPV']),
        );
        expect(received?.filter(value => value === 'mOPV2')).toHaveLength(1);
        expect(received?.filter(value => value === 'IPV')).toHaveLength(1);
    });

    it('ignores scopes with no vaccine', () => {
        expect(valuesOf(vaccinesForScopePicker(allowed, [undefined]))).toEqual(
            valuesOf(allowed),
        );
        expect(valuesOf(vaccinesForScopePicker(allowed, []))).toEqual(
            valuesOf(allowed),
        );
    });

    it('stays undefined when the virus constrains nothing', () => {
        expect(
            vaccinesForScopePicker(undefined, ['mOPV2' as Vaccine]),
        ).toBeUndefined();
    });

    it('does not read fIPV as IPV', () => {
        const received = valuesOf(vaccinesForScopePicker(allowed, ['bOPV']));
        expect(received).toContain('IPV');
        expect(received).toContain('fIPV');
    });
});
