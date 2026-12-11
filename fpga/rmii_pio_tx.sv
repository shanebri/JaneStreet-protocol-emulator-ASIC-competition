`default_nettype none

// FPGA fixture host. The ASIC top and its nibble bus are used directly.
module rmii_pio_tx (
    input wire clk, reset, start, send_frame,
    output wire ready,
    output reg completed,
    output wire failed,
    output wire [2:0] tx
);
    import rmii_fixture::*;
    typedef enum logic [2:0] {INIT, IDLE, PREFILL, RUN, WAIT_SPACE, STREAM, FINISH, FAIL} state_t;
    state_t state;
    reg frame_mode, bus_pause;
    reg [5:0] init_index;
    reg [4:0] word_index;
    reg [1:0] byte_index;
    reg [12:0] watchdog;
    wire [4:0] last_word = frame_mode ? FRAME_WORDS : 5'd1;
    wire [31:0] stream_word = word_index == 0
        ? (frame_mode ? FRAME_DIBITS_MINUS_ONE : 32'd15)
        : (frame_mode ? frame_word(word_index - 1'b1) : 32'he4e4e4e4);
    wire [11:0] init_command = init_write(init_index);

    reg [3:0] address;
    reg [7:0] write_data;
    always @* begin
        address = 1;  // STATUS for polling states
        write_data = 0;
        case (state)
            INIT: {address, write_data} = init_command;
            PREFILL, STREAM: begin
                case (byte_index)
                    0: {address, write_data} = {4'h6, stream_word[7:0]};
                    1: {address, write_data} = {4'h7, stream_word[15:8]};
                    2: {address, write_data} = {4'h9, stream_word[23:16]};
                    3: {address, write_data} = {4'ha, stream_word[31:24]};
                endcase
            end
            RUN: {address, write_data} = {4'h0, 8'h01};  // START
            default: ;
        endcase
    end

    wire read_cycle = state == WAIT_SPACE || state == FINISH;
    wire request_valid = !bus_pause && state != IDLE && state != FAIL;
    wire [5:0] request = request_valid ? {read_cycle, !read_cycle, address} : 6'd0;
    wire [5:0] control;
    wire [3:0] nibble_out;
    wire [7:0] pio_out, pio_data, status;
    wire bus_done;
    byte_nibble_host host (
        .clk(clk), .reset(reset), .request(request), .write_data(write_data),
        .nibble_in(pio_data[3:0]), .control(control), .nibble_out(nibble_out),
        .read_data(status), .done(bus_done)
    );
    tt_um_shanebri_top pio (
        .clk(clk), .rst_n(!reset), .ena(1'b1), .ui_in({2'b00, control}),
        .uio_in({4'd0, nibble_out}), .uo_out(pio_out),
        .uio_out(pio_data), .uio_oe()
    );

    assign ready = state == IDLE;
    assign failed = state == FAIL;
    // Launch together on the rising edge. The PHY samples the previous value
    // at that edge and the new value on the next one. XDC checks setup and hold.
    reg [2:0] tx_pins = 0;
    always @(posedge clk) begin
        tx_pins <= reset || failed ? 3'd0 : pio_out[3:1];
    end
    assign tx = tx_pins;

    always @(posedge clk) begin
        if (reset) begin
            state <= INIT;
            init_index <= 0;
            word_index <= 0;
            byte_index <= 0;
            bus_pause <= 0;
            frame_mode <= 0;
            completed <= 0;
            watchdog <= 0;
        end else begin
            if (state == IDLE && start) begin
                state <= PREFILL;
                frame_mode <= send_frame;
                word_index <= 0;
                byte_index <= 0;
                completed <= 0;
            end

            if (state == INIT || state == IDLE || state == FAIL) watchdog <= 0;
            else watchdog <= watchdog + 1'b1;

            if (bus_pause) bus_pause <= 0;
            else if (bus_done && request_valid) begin
                bus_pause <= 1;
                case (state)
                    INIT: begin
                        if (init_index == LAST_INIT) state <= IDLE;
                        else init_index <= init_index + 1'b1;
                    end
                    PREFILL, STREAM: begin
                        byte_index <= byte_index + 1'b1;
                        if (byte_index == 3) begin
                            word_index <= word_index + 1'b1;
                            if (state == PREFILL) begin
                                if (word_index == 3 || word_index == last_word) state <= RUN;
                            end else state <= word_index == last_word ? FINISH : WAIT_SPACE;
                        end
                    end
                    RUN: state <= word_index > last_word ? FINISH : WAIT_SPACE;
                    WAIT_SPACE, FINISH: begin
                        if (status[6] || status[2]) state <= FAIL;  // overflow or PIO fault
                        else if (state == WAIT_SPACE) begin
                            if (!status[0]) state <= FAIL;
                            else if (!status[3]) state <= STREAM;
                        end else if (!status[0]) begin
                            state <= IDLE;
                            completed <= 1;
                        end
                    end
                    default: ;
                endcase
            end
            if (&watchdog) state <= FAIL;
        end
    end
endmodule

`default_nettype wire
