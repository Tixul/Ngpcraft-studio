import "jest-extended";
import middleware from "../../../../src/store/features/clipboard/clipboardMiddleware";
import actions from "../../../../src/store/features/clipboard/clipboardActions";
import { RootState } from "store/storeTypes";
import { dummyActorNormalized, dummySceneNormalized } from "../../../dummydata";
import { MiddlewareAPI, Dispatch, UnknownAction } from "@reduxjs/toolkit";
import {
  ClipboardTypeActors,
  ClipboardTypeScenes,
} from "../../../../src/store/features/clipboard/clipboardTypes";
import API from "../../../__mocks__/apiMock";

jest.mock("../../../__mocks__/apiMock");

const mockedAPI = jest.mocked(API);
const mockedClipboard = mockedAPI.clipboard;

test("Should be able to copy actor to clipboard", async () => {
  mockedClipboard.writeBuffer.mockClear();

  const store = {
    getState: () => ({
      project: {
        present: {
          entities: {
            actors: {
              entities: {
                [dummyActorNormalized.id]: dummyActorNormalized,
              },
              ids: [dummyActorNormalized.id],
            },
            customEvents: {
              entities: {},
              ids: [],
            },
            actorPrefabs: {
              entities: {},
              ids: [],
            },
            variables: {
              entities: {},
              ids: [],
            },
            scriptEvents: {
              entities: {},
              ids: [],
            },
          },
        },
      },
    }),
    dispatch: jest.fn(),
  } as unknown as MiddlewareAPI<Dispatch<UnknownAction>, RootState>;

  const next = jest.fn();
  const action = actions.copyActors({
    actorIds: [dummyActorNormalized.id],
  });

  await middleware(store)(next)(action);

  expect(next).toHaveBeenCalledWith(action);
  expect(mockedClipboard.writeBuffer).toHaveBeenCalledWith(
    ClipboardTypeActors,
    Buffer.from(
      JSON.stringify({
        actors: [dummyActorNormalized],
        customEvents: [],
        variables: [],
        scriptEvents: [],
        actorPrefabs: [],
      }),
      "utf8",
    ),
  );
});

test("Should include referenced variables when copying actor", async () => {
  mockedClipboard.writeBuffer.mockClear();

  const store = {
    getState: () => ({
      project: {
        present: {
          entities: {
            actors: {
              entities: {
                [dummyActorNormalized.id]: dummyActorNormalized,
              },
              ids: [dummyActorNormalized.id],
            },
            customEvents: {
              entities: {},
              ids: [],
            },
            variables: {
              entities: {
                [`${dummyActorNormalized.id}_L0`]: {
                  id: `${dummyActorNormalized.id}_L0`,
                  name: "Actor Local",
                },
                // eslint-disable-next-line camelcase
                actor2_L0: {
                  id: "actor2_L0",
                  name: "Actor Local",
                },
              },
              ids: [`${dummyActorNormalized.id}_L0`, "actor2_L0"],
            },
            scriptEvents: {
              entities: {},
              ids: [],
            },
            actorPrefabs: {
              entities: {},
              ids: [],
            },
          },
        },
      },
    }),
    dispatch: jest.fn(),
  } as unknown as MiddlewareAPI<Dispatch<UnknownAction>, RootState>;

  const next = jest.fn();
  const action = actions.copyActors({
    actorIds: [dummyActorNormalized.id],
  });

  await middleware(store)(next)(action);

  expect(next).toHaveBeenCalledWith(action);
  expect(mockedClipboard.writeBuffer).toHaveBeenCalledWith(
    ClipboardTypeActors,
    Buffer.from(
      JSON.stringify({
        actors: [dummyActorNormalized],
        customEvents: [],
        variables: [
          {
            id: `${dummyActorNormalized.id}_L0`,
            name: "Actor Local",
          },
        ],
        scriptEvents: [],
        actorPrefabs: [],
      }),
      "utf8",
    ),
  );
});

test("Should copy the ngpcraft.json settings of a pasted scene to its new id", async () => {
  const none = { entities: {}, ids: [] };
  const scene = { ...dummySceneNormalized, id: "fight" };
  mockedClipboard.readBuffer.mockImplementation(async (format: string) =>
    Buffer.from(
      format === ClipboardTypeScenes
        ? JSON.stringify({
            scenes: [scene],
            actors: [],
            triggers: [],
            customEvents: [],
            variables: [],
            scriptEvents: [],
            actorPrefabs: [],
            triggerPrefabs: [],
          })
        : "",
      "utf8",
    ),
  );
  const fighting = { fighters: ["fighters/kai.json"] };
  const store = {
    getState: () => ({
      project: {
        present: {
          entities: {
            customEvents: none,
            actorPrefabs: none,
            triggerPrefabs: none,
            scriptEvents: none,
          },
        },
      },
      scriptEventDefs: { lookup: {} },
      ngpcraft: {
        extension: {
          schema: "ngpcraft-project/1",
          resources: { fight: { fighting }, other: { fighting: null } },
        },
      },
    }),
    dispatch: jest.fn(),
  } as unknown as MiddlewareAPI<Dispatch<UnknownAction>, RootState>;

  await middleware(store)(jest.fn())(actions.pasteSceneAt({ x: 10, y: 20 }));

  const sent = (store.dispatch as jest.Mock).mock.calls.map(([a]) => a);
  const added = sent.find((a) => a.type === "entities/addScene");
  expect(added.payload.sceneId).not.toEqual("fight");
  expect(
    sent.filter((a) => a.type === "ngpcraft/setResourceSetting"),
  ).toMatchObject([
    {
      payload: {
        resourceId: added.payload.sceneId,
        key: "fighting",
        value: fighting,
      },
    },
  ]);
});
